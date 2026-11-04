# fdtrx_ctrl.py
# FDTRX control via Teensy serial interface (SPI_FDTRX.ino protocol)
# Register names from: UCD_ChipSetup_20260310_Pingda.pdf, pp. 8-10
#
# Copyright: Pingda Guan, Dennis Andrade-Miceli, Piotr Kaczmarczyk
#            School of Electrical and Electronic Engineering
#            University College Dublin
#            Last update: 2026-06

import re
import time
import serial
from serial.tools import list_ports

# ---------------------------------------------------------------------------
# Register map — names from UCD_ChipSetup_20260310_Pingda.pdf, pp. 8-10
# ---------------------------------------------------------------------------

# SPI Table: ZBAL (TRX built-in)
ZBAL_REGS = {
    'SWP1': 1,   # ZBAL cap bank: parallel 1  (default 0x08, range 0x00-0x0F)
    'SWP2': 2,   # ZBAL cap bank: parallel 2
    'SWP3': 3,   # ZBAL cap bank: parallel 3
    'SWS1': 4,   # ZBAL cap bank: shunt 1
    'SWS2': 5,   # ZBAL cap bank: shunt 2
    'SWS3': 6,   # ZBAL cap bank: shunt 3
    'SWX':  7,   # ZBAL cap bank: input
}

# SPI Table: SIC
SIC_REGS = {
    'ATT':   8,   # Reg8[4]=ATT<1> (16 dB), Reg8[0]=ATT<0> (8 dB); 0=THRU, 1=ATT
    'SWMIQ': 9,   # VGPS main quadrant: Reg9[4]=SWMI, Reg9[0]=SWMQ
    'SWAIQ': 10,  # VGPS aux quadrant:  Reg10[4]=SWAI=1-SWMI, Reg10[0]=SWAQ=1-SWMQ
    'GC':    11,  # VGPS gain control:  0x00/0xFF = max, 0x7F/0x80 = min
    'PSM':   12,  # VGPS main phase control: 0x00-0x7F (0-90 deg)
    'PSA':   13,  # VGPS auxiliary phase control (mirrors PSM by default)
}

# SPI Table: ZBAL (standalone, for standalone characterisation)
ZBAL_SA_REGS = {
    'SWP1_SA': 26,  # ZBAL standalone cap bank: parallel 1
    'SWP2_SA': 27,  # ZBAL standalone cap bank: parallel 2
    'SWP3_SA': 28,  # ZBAL standalone cap bank: parallel 3
    'SWS1_SA': 29,  # ZBAL standalone cap bank: shunt 1
    'SWS2_SA': 30,  # ZBAL standalone cap bank: shunt 2
    'SWS3_SA': 31,  # ZBAL standalone cap bank: shunt 3
    'SWX_SA':  32,  # ZBAL standalone cap bank: input
}

# All registers combined
ALL_REGS = {**ZBAL_REGS, **SIC_REGS, **ZBAL_SA_REGS}

# Default register values (as in fdtrx_set_defaults() in SPI_FDTRX.ino)
DEFAULT_VALUES = {
    1: 0x08,  2: 0x08,  3: 0x08,  4: 0x08,  5: 0x08,  6: 0x08,  7: 0x08,
    8: 0x00,  9: 0x00, 10: 0x11, 11: 0x00, 12: 0x00, 13: 0x00,
    26: 0x08, 27: 0x08, 28: 0x08, 29: 0x08, 30: 0x08, 31: 0x08, 32: 0x08,
}


# ---------------------------------------------------------------------------
# FDTRX class
# ---------------------------------------------------------------------------

class FDTRX:
    '''
    FDTRX DUT control via Teensy serial (SPI_FDTRX.ino command protocol).

    Commands understood by the Teensy firmware:
        c                         Hardware reset and clear all registers
        a                         Read all registers
        r <addr>                  Read one register, e.g.  r 1
        w <addr> <data>           Write one register, e.g.  w 1 0x08
        z <v1> ... <v7>           Write SWP1..SWX in one serial transaction
        t                         SPI register write/read test

    Examples
    --------
    dut = FDTRX('/dev/cu.usbmodemXXXX')
    dut.reset()
    dut.test()
    dut.set_defaults()
    dut.write_reg(1, 0x05)           # write by address
    dut.write_reg_by_name('SWP1', 5) # write by register name
    val = dut.read_reg(1)
    vals = dut.read_all()
    dut.close()
    '''

    def __init__(self, port, baudrate=115200, timeout=0.25, boot_wait=1.2):
        '''
        Open serial connection to Teensy running SPI_FDTRX.ino.

        Parameters
        ----------
        port : str
            Serial port, e.g. '/dev/cu.usbmodem159799001' or 'COM5'
        baudrate : int
            Baud rate (must match Teensy firmware, default 115200)
        timeout : float
            Read timeout in seconds
        boot_wait : float
            Wait after opening the port for the Teensy USB serial reset
        '''
        self.timeout = timeout
        self.ser = serial.Serial(port, baudrate, timeout=timeout, write_timeout=timeout)
        time.sleep(boot_wait)
        self._drain()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _drain(self):
        '''Discard any buffered data from the Teensy startup/reset sequence.'''
        time.sleep(0.05)
        self.ser.reset_input_buffer()

    def _readline(self, timeout=None):
        '''Read one response line from Teensy. Returns an empty string on timeout.'''
        original_timeout = self.ser.timeout
        if timeout is not None:
            self.ser.timeout = timeout
        try:
            raw = self.ser.readline()
        finally:
            self.ser.timeout = original_timeout
        return raw.decode('utf-8', errors='replace').strip()

    def _send(self, cmd):
        self.ser.reset_input_buffer()
        self.ser.write((cmd + '\n').encode('ascii'))
        self.ser.flush()

    def _cmd(self, cmd, timeout=None):
        '''Send one command and return one response line.'''
        self._send(cmd)
        return self._readline(timeout or self.timeout)

    def _cmd_multiline(self, cmd, timeout=1.5, terminator='DONE'):
        '''Send one command and collect response lines until terminator or timeout.'''
        self._send(cmd)
        lines = []
        deadline = time.time() + timeout
        while time.time() < deadline:
            remaining = max(0.01, deadline - time.time())
            line = self._readline(timeout=remaining)
            if not line:
                break
            lines.append(line)
            if terminator and line == terminator:
                break
        return lines

    @staticmethod
    def _parse_register_line(line):
        new_match = re.match(r'^REG\s+(\d+)\s+([0-9A-Fa-f]{2})$', line)
        if new_match:
            return int(new_match.group(1)), int(new_match.group(2), 16)

        old_match = re.match(r'^Reg:(\d+)\s+Val:\s*0x([0-9A-Fa-f]+)$', line)
        if old_match:
            return int(old_match.group(1)), int(old_match.group(2), 16)

        return None

    @staticmethod
    def _parse_value_line(line):
        new_match = re.match(r'^VAL\s+([0-9A-Fa-f]{2})$', line)
        if new_match:
            return int(new_match.group(1), 16)

        old_match = re.match(r'^Value:\s*0x([0-9A-Fa-f]+)$', line)
        if old_match:
            return int(old_match.group(1), 16)

        return None

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def help(self):
        '''Print the supported Python-side API.'''
        print('Supported methods: reset, test, set_defaults, read_all, read_reg,')
        print('write_reg, write_zbal_regs, write_reg_by_name, read_reg_by_name, close')

    def reset(self):
        '''
        Hardware-reset the DUT via SPI_RST pin, then zero all registers.
        Equivalent to firmware command "c".
        '''
        line = self._cmd('c', timeout=1.0)
        return [line] if line else []

    def test(self):
        '''
        Run the SPI write/read test for all registers (0x00, 0xFF, random).
        Equivalent to firmware command "t".
        Returns list of response lines.
        '''
        print('Running SPI register test...')
        line = self._cmd('t', timeout=3.0)
        lines = [line] if line else []
        for item in lines:
            print(item)
        return lines

    def set_defaults(self, default_values=None):
        '''
        Set registers to defaults using standard write commands.

        Parameters
        ----------
        default_values : dict[int, int] or None
            Mapping address -> value (0..255). If None, uses DEFAULT_VALUES.
        '''
        values = DEFAULT_VALUES if default_values is None else default_values
        if not isinstance(values, dict):
            raise ValueError('default_values must be a dict {address: value}.')

        written = 0
        for addr in sorted(values):
            val = int(values[addr])
            self.write_reg(int(addr), val)
            written += 1
        return written

    def read_all(self):
        '''
        Read all registers and return a dict {addr: value}.
        Equivalent to firmware command "a".
        '''
        lines = self._cmd_multiline('a', timeout=10.0, terminator='DONE')
        reg_vals = {}
        for line in lines:
            parsed = self._parse_register_line(line)
            if parsed is not None:
                addr, value = parsed
                reg_vals[addr] = value
        return reg_vals

    def write_reg(self, addr, val):
        '''
        Write <val> to register at <addr>.
        Equivalent to firmware command "w <addr> <val>".

        Parameters
        ----------
        addr : int   Register address (1-32)
        val  : int   Value to write (0-255)
        '''
        response = self._cmd(f'w {addr} {val}', timeout=0.4)
        if response not in ('OK', '') and not response.startswith('Wrote'):
            raise RuntimeError(f'Unexpected write response: {response}')
        return [response] if response else []

    def write_zbal_regs(self, values):
        '''Write SWP1..SWX in a single serial command. Values must contain 7 bytes.'''
        if len(values) != 7:
            raise ValueError('write_zbal_regs() expects exactly 7 values.')

        int_values = [int(value) for value in values]
        for value in int_values:
            if value < 0 or value > 0xFF:
                raise ValueError('Each ZBAL value must be in the range 0..255.')

        response = self._cmd('z ' + ' '.join(str(value) for value in int_values), timeout=0.4)
        if response == 'OK':
            return True
        if response.startswith('ERR'):
            raise RuntimeError(response)

        # Compatibility fallback for older firmware: perform 7 individual writes.
        for addr, value in zip(range(1, 8), int_values):
            self.write_reg(addr, value)
        return False

    def read_reg(self, addr):
        '''
        Read one register value.
        Equivalent to firmware command "r <addr>".

        Returns
        -------
        int or None
        '''
        line = self._cmd(f'r {addr}', timeout=0.4)
        value = self._parse_value_line(line)
        if value is not None:
            return value
        return None

    def write_reg_by_name(self, name, val):
        '''
        Write register by name (as defined in the register map above).

        Parameters
        ----------
        name : str   Register name, e.g. 'SWP1', 'GC', 'PSM', 'SWP1_SA'
        val  : int   Value to write
        '''
        if name not in ALL_REGS:
            raise ValueError(
                f"Unknown register '{name}'. Valid names: {list(ALL_REGS.keys())}"
            )
        return self.write_reg(ALL_REGS[name], val)

    def read_reg_by_name(self, name):
        '''Read register by name. Returns int or None.'''
        if name not in ALL_REGS:
            raise ValueError(
                f"Unknown register '{name}'. Valid names: {list(ALL_REGS.keys())}"
            )
        return self.read_reg(ALL_REGS[name])

    def close(self):
        '''Close the serial connection.'''
        if self.ser.is_open:
            self.ser.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def list_serial_ports():
    '''Print all available serial ports.'''
    ports = list(list_ports.comports())
    if not ports:
        print('No serial ports found.')
    for p in ports:
        print(f'  {p.device}  [{p.description}]  SN={p.serial_number}')
    return ports
