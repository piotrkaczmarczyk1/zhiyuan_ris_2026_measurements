#include <SPI.h>

// Minimal FDTRX firmware for PyZbalSweep.
// Authors: Pingda Guan, Dennis Andrade-Miceli, Piotr Kaczmarczyk

namespace {

constexpr uint8_t SLAVE_SELECT_PIN = 10;
constexpr uint8_t SPI_RST_PIN = 14;
constexpr uint8_t ADDR_START = 1;
constexpr uint8_t ADDR_END = 32;
constexpr unsigned long SERIAL_BAUD = 115200;
SPISettings FDTRX_SPI(8000000, MSBFIRST, SPI_MODE0);

char input_buffer[96];
size_t input_length = 0;

bool is_valid_address(long address) {
  return address >= ADDR_START && address <= ADDR_END;
}

char* skip_spaces(char* cursor) {
  while (*cursor == ' ' || *cursor == '\t') {
    ++cursor;
  }
  return cursor;
}

bool parse_long(char*& cursor, long& value) {
  cursor = skip_spaces(cursor);
  if (*cursor == '\0') {
    return false;
  }

  char* end_ptr = nullptr;
  value = strtol(cursor, &end_ptr, 0);
  if (end_ptr == cursor) {
    return false;
  }

  cursor = end_ptr;
  return true;
}

void print_hex_byte(uint8_t value) {
  if (value < 0x10) {
    Serial.write('0');
  }
  Serial.print(value, HEX);
}

void sig_pulse(uint8_t pin, int duration_us) {
  digitalWrite(pin, LOW);
  delayMicroseconds(duration_us);
  digitalWrite(pin, HIGH);
  delayMicroseconds(duration_us);
  digitalWrite(pin, LOW);
}

void spi_write_byte_to_address(uint8_t address, uint8_t value) {
  SPI.beginTransaction(FDTRX_SPI);
  digitalWrite(SLAVE_SELECT_PIN, LOW);
  SPI.transfer(address);
  SPI.transfer(value);
  digitalWrite(SLAVE_SELECT_PIN, HIGH);
  SPI.endTransaction();
}

uint8_t spi_read_byte_from_address(uint8_t address) {
  SPI.beginTransaction(FDTRX_SPI);
  digitalWrite(SLAVE_SELECT_PIN, LOW);
  SPI.transfer(static_cast<uint8_t>(address | 0x80));
  uint8_t out = SPI.transfer(0x00);
  digitalWrite(SLAVE_SELECT_PIN, HIGH);
  SPI.endTransaction();
  return out;
}

void spi_reset() {
  for (uint8_t address = ADDR_START; address <= ADDR_END; ++address) {
    spi_write_byte_to_address(address, 0x00);
  }
}

void hardware_reset_and_clear() {
  sig_pulse(SPI_RST_PIN, 100);
  spi_reset();
}

void send_ok() {
  Serial.println(F("OK"));
}

void send_error() {
  Serial.println(F("ERR"));
}

void handle_reset() {
  hardware_reset_and_clear();
  send_ok();
}

void handle_read_all() {
  for (uint8_t address = ADDR_START; address <= ADDR_END; ++address) {
    Serial.print(F("REG "));
    Serial.print(address);
    Serial.write(' ');
    print_hex_byte(spi_read_byte_from_address(address));
    Serial.write('\n');
  }
  Serial.println(F("DONE"));
}

void handle_read(char* cursor) {
  long address = 0;
  if (!parse_long(cursor, address) || !is_valid_address(address)) {
    send_error();
    return;
  }

  Serial.print(F("VAL "));
  print_hex_byte(spi_read_byte_from_address(static_cast<uint8_t>(address)));
  Serial.write('\n');
}

void handle_write(char* cursor) {
  long address = 0;
  long value = 0;
  if (!parse_long(cursor, address) || !parse_long(cursor, value)) {
    send_error();
    return;
  }

  if (!is_valid_address(address) || value < 0 || value > 0xFF) {
    send_error();
    return;
  }

  spi_write_byte_to_address(static_cast<uint8_t>(address), static_cast<uint8_t>(value));
  send_ok();
}

void handle_write_zbal(char* cursor) {
  uint8_t values[7];
  for (uint8_t index = 0; index < 7; ++index) {
    long value = 0;
    if (!parse_long(cursor, value) || value < 0 || value > 0xFF) {
      send_error();
      return;
    }
    values[index] = static_cast<uint8_t>(value);
  }

  for (uint8_t index = 0; index < 7; ++index) {
    spi_write_byte_to_address(static_cast<uint8_t>(index + 1), values[index]);
  }
  send_ok();
}

void handle_test() {
  for (uint8_t address = ADDR_START; address <= ADDR_END; ++address) {
    const uint8_t patterns[3] = {0x00, 0xFF, static_cast<uint8_t>((address * 37U) & 0xFFU)};
    for (uint8_t index = 0; index < 3; ++index) {
      uint8_t expected = patterns[index];
      spi_write_byte_to_address(address, expected);
      uint8_t read_back = spi_read_byte_from_address(address);
      if (read_back != expected) {
        Serial.print(F("FAIL "));
        Serial.print(address);
        Serial.write(' ');
        print_hex_byte(expected);
        Serial.write(' ');
        print_hex_byte(read_back);
        Serial.write('\n');
        return;
      }
    }
  }

  spi_reset();
  Serial.println(F("PASS"));
}

bool read_serial_line() {
  while (Serial.available() > 0) {
    char ch = static_cast<char>(Serial.read());
    if (ch == '\r') {
      continue;
    }

    if (ch == '\n') {
      input_buffer[input_length] = '\0';
      bool ready = input_length > 0;
      input_length = 0;
      return ready;
    }

    if (input_length < sizeof(input_buffer) - 1) {
      input_buffer[input_length++] = ch;
    }
  }

  return false;
}

void dispatch_command(char* line) {
  char* cursor = skip_spaces(line);
  if (*cursor == '\0') {
    return;
  }

  char command = *cursor++;
  cursor = skip_spaces(cursor);

  switch (command) {
    case 'a':
      handle_read_all();
      break;
    case 'c':
      handle_reset();
      break;
    case 'r':
      handle_read(cursor);
      break;
    case 't':
      handle_test();
      break;
    case 'w':
      handle_write(cursor);
      break;
    case 'z':
      handle_write_zbal(cursor);
      break;
    default:
      send_error();
      break;
  }
}

}  // namespace

void setup() {
  pinMode(SLAVE_SELECT_PIN, OUTPUT);
  digitalWrite(SLAVE_SELECT_PIN, HIGH);
  pinMode(SPI_RST_PIN, OUTPUT);
  digitalWrite(SPI_RST_PIN, LOW);

  SPI.begin();
  Serial.begin(SERIAL_BAUD);
  while (!Serial && millis() < 1500) {
  }

  delay(20);
  hardware_reset_and_clear();
}

void loop() {
  if (read_serial_line()) {
    dispatch_command(input_buffer);
  }
}