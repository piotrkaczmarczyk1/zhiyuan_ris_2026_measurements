# ris_ctrl.py
# RIS control via Teensy serial interface.
#
# Copyright: Pingda Guan, Dennis Andrade-Miceli, Piotr Kaczmarczyk
#            School of Electrical and Electronic Engineering

import random
import re
import time

import serial
from serial.tools import list_ports


REGISTER_BANK = 1
REGISTER_CONTROL = 2
REGISTER_ADDRESSES = (REGISTER_BANK, REGISTER_CONTROL)
SPI_REGISTER_START = 1
SPI_REGISTER_STOP = 32

# Bank positions are numbered 9 through 1 in the chip mapping.
# Each pair is (bank bit index, register 1 bit index).
BANK_REGISTER1_BIT_MAP = (
    (8, 5),  # Bank 9 -> OUT01<5>
    (7, 6),  # Bank 8 -> OUT01<6>
    (6, 7),  # Bank 7 -> OUT01<7>
    (4, 0),  # Bank 5 -> OUT01<0>
    (3, 1),  # Bank 4 -> OUT01<1>
    (2, 2),  # Bank 3 -> OUT01<2>
    (1, 3),  # Bank 2 -> OUT01<3>
    (0, 4),  # Bank 1 -> OUT01<4>
)
BANK_REGISTER2_BIT = 0  # Bank 6 -> OUT02<0>

CROSS_SWITCH_FIRST_BIT = 2  # OUT02<1>
CROSS_SWITCH_SECOND_BIT = 1  # OUT02<2>
CROSS_SWITCH_MASK = (1 << CROSS_SWITCH_FIRST_BIT) | (1 << CROSS_SWITCH_SECOND_BIT)
CROSS_SWITCH_01 = 1 << CROSS_SWITCH_SECOND_BIT
CROSS_SWITCH_10 = 1 << CROSS_SWITCH_FIRST_BIT

DEFAULT_BANK = 0b100_100_100
DEFAULT_CROSS_SWITCH = CROSS_SWITCH_10


def _pack_bank(bank_value):
    """Convert a 9-bit bank value into register 1 and register 2 bank bits."""
    reg1_value = 0
    for bank_bit, register_bit in BANK_REGISTER1_BIT_MAP:
        reg1_value |= ((bank_value >> bank_bit) & 1) << register_bit

    reg2_bank_value = ((bank_value >> 5) & 1) << BANK_REGISTER2_BIT
    return reg1_value, reg2_bank_value


def _default_register_values():
    """Compute default register 1 and 2 values from the default bank and switch."""
    reg1_value, reg2_bank_value = _pack_bank(DEFAULT_BANK)
    return reg1_value, reg2_bank_value | DEFAULT_CROSS_SWITCH


DEFAULT_REG1_VALUE, DEFAULT_REG2_VALUE = _default_register_values()


class RIS:
    """Control a RIS chip through the Teensy ``r`` and ``w`` serial commands.

    Example
    -------
    ris = RIS('/dev/cu.usbmodemXXXX')
    ris.set_defaults()
    ris.write_bank(0b100_100_100)
    ris.set_cross_switch_01()
    ris.close()
    """

    def __init__(self, port, baudrate=115200, timeout=0.25, boot_wait=1.2):
        """Open a serial connection to the Teensy."""
        self.timeout = timeout
        self.ser = serial.Serial(port, baudrate, timeout=timeout, write_timeout=timeout)
        time.sleep(boot_wait)
        self._drain()

    def _drain(self):
        """Discard buffered data after opening the serial port."""
        time.sleep(0.05)
        self.ser.reset_input_buffer()

    def _readline(self, timeout=None):
        """Read one response line, returning an empty string on timeout."""
        original_timeout = self.ser.timeout
        if timeout is not None:
            self.ser.timeout = timeout
        try:
            raw = self.ser.readline()
        finally:
            self.ser.timeout = original_timeout
        return raw.decode('utf-8', errors='replace').strip()

    def _send(self, command):
        self.ser.reset_input_buffer()
        self.ser.write((command + '\n').encode('ascii'))
        self.ser.flush()

    def _command(self, command, timeout=None):
        self._send(command)
        return self._readline(timeout or self.timeout)

    @staticmethod
    def _validate_register(address):
        if type(address) is not int or address not in REGISTER_ADDRESSES:
            raise ValueError('RIS register address must be 1 or 2.')

    @staticmethod
    def _validate_byte(value):
        if type(value) is not int or not 0 <= value <= 0xFF:
            raise ValueError('Register value must be an integer in the range 0..255.')

    def write_reg(self, address, value):
        """Write one byte to RIS register 1 or 2."""
        self._validate_register(address)
        self._validate_byte(value)
        self._write_spi_register(address, value)
        return True

    def read_reg(self, address):
        """Read one byte from RIS register 1 or 2."""
        self._validate_register(address)
        return self._read_spi_register(address)

    def write_and_verify(self, address, value):
        """Write one byte to SPI register and verify it by reading it back."""
        self.write_reg(address, value)
        readback = self.read_reg(address)
        if readback != value:
            raise RuntimeError(
                f'Register {address} readback mismatch: '
                f'wrote 0x{value:02X}, read 0x{readback:02X}.'
            )
        return True

    def _read_spi_register(self, address):
        response = self._command(f'r {address}', timeout=0.4)
        match = re.fullmatch(r'VAL\s+([0-9A-Fa-f]{2})', response)
        if match is None:
            raise RuntimeError(
                f'Unexpected read response for SPI register {address}: {response!r}'
            )
        return int(match.group(1), 16)

    def _write_spi_register(self, address, value):
        response = self._command(f'w {address} {value}', timeout=0.4)
        if response != 'OK':
            raise RuntimeError(
                f'Unexpected write response for SPI register {address}: {response!r}'
            )

    def test_spi_registers(self, start=SPI_REGISTER_START, stop=SPI_REGISTER_STOP):
        """Test SPI register read/write using zero, one, 0x55, 0xAA, and random patterns.

        WARNING: THIS TEST CAN SET UNDEFINED CHIP STATES. USE IT CONSCIOUSLY,
        FOR EXAMPLE ONLY WHEN THE ANALOG SECTION IS UNPOWERED.

        The stop address is inclusive. Original register values are restored
        after the test, including when a pattern check fails.
        """
        if type(start) is not int or type(stop) is not int:
            raise ValueError('Register start and stop must be integers.')
        if not SPI_REGISTER_START <= start <= stop <= SPI_REGISTER_STOP:
            raise ValueError(
                f'Register range must be within '
                f'{SPI_REGISTER_START}..{SPI_REGISTER_STOP}, with start <= stop.'
            )

        original_values = {
            address: self._read_spi_register(address)
            for address in range(start, stop + 1)
        }
        fixed_patterns = (0x00, 0xFF, 0x55, 0xAA)

        try:
            for address in range(start, stop + 1):
                patterns = (*fixed_patterns, random.randrange(0x100))
                for expected in patterns:
                    self._write_spi_register(address, expected)
                    actual = self._read_spi_register(address)
                    if actual != expected:
                        raise RuntimeError(
                            f'SPI register {address} readback mismatch: '
                            f'wrote 0x{expected:02X}, read 0x{actual:02X}.'
                        )
        finally:
            for address, value in original_values.items():
                self._write_spi_register(address, value)
                actual = self._read_spi_register(address)
                if actual != value:
                    raise RuntimeError(
                        f'Failed to restore SPI register {address}: '
                        f'wrote 0x{value:02X}, read 0x{actual:02X}.'
                    )

        return True

    @staticmethod
    def _validate_bank_value(bank_value):
        if type(bank_value) is not int or not 0 <= bank_value <= 0x1FF:
            raise ValueError('Bank value must be a 9-bit integer in the range 0..511.')

    def write_bank(self, bank_value):
        """Write a 9-bit bank value while preserving the cross-switch setting."""
        self._validate_bank_value(bank_value)
        reg1_value, reg2_bank_value = _pack_bank(bank_value)
        reg2_value = self.read_reg(REGISTER_CONTROL)
        reg2_value = (reg2_value & ~(1 << BANK_REGISTER2_BIT)) | reg2_bank_value
        self.write_reg(REGISTER_BANK, reg1_value)
        self.write_reg(REGISTER_CONTROL, reg2_value)

    def _set_cross_switch(self, position):
        reg2_value = self.read_reg(REGISTER_CONTROL)
        reg2_value = (reg2_value & ~CROSS_SWITCH_MASK) | position
        self.write_reg(REGISTER_CONTROL, reg2_value)

    def set_cross_switch_01(self):
        """Set OUT02<1>=0 and OUT02<2>=1 (cross-switch position ``01``)."""
        self._set_cross_switch(CROSS_SWITCH_01)

    def set_cross_switch_10(self):
        """Set OUT02<1>=1 and OUT02<2>=0 (cross-switch position ``10``)."""
        self._set_cross_switch(CROSS_SWITCH_10)

    def toggle_cross_switch(self):
        """Toggle between ``01`` and ``10``; reject any other current state."""
        reg2_value = self.read_reg(REGISTER_CONTROL)
        current_position = reg2_value & CROSS_SWITCH_MASK
        if current_position == CROSS_SWITCH_01:
            self.write_reg(
                REGISTER_CONTROL,
                (reg2_value & ~CROSS_SWITCH_MASK) | CROSS_SWITCH_10,
            )
        elif current_position == CROSS_SWITCH_10:
            self.write_reg(
                REGISTER_CONTROL,
                (reg2_value & ~CROSS_SWITCH_MASK) | CROSS_SWITCH_01,
            )
        else:
            raise RuntimeError(
                'Cross-switch is not in a valid position (expected 01 or 10).'
            )

    def reset(self):
        """Write zero to both RIS registers."""
        self.write_reg(REGISTER_BANK, 0)
        self.write_reg(REGISTER_CONTROL, 0)

    def set_defaults(self):
        """Set the default bank value and cross-switch position ``10``."""
        self.write_reg(REGISTER_BANK, DEFAULT_REG1_VALUE)
        self.write_reg(REGISTER_CONTROL, DEFAULT_REG2_VALUE)

    def close(self):
        """Close the serial connection."""
        if self.ser.is_open:
            self.ser.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


def list_serial_ports():
    """Print available serial ports and return their port information."""
    ports = list(list_ports.comports())
    if not ports:
        print('No serial ports found.')
    for port in ports:
        print(f'  {port.device}  [{port.description}]  SN={port.serial_number}')
    return ports
