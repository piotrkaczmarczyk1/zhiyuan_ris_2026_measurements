"""RIS sweeps coordinated with PNA-X measurements."""

import json
import math
import os
import time
from datetime import datetime


THREE_PORT_SPARAMS = ("S11", "S22", "S33", "S21", "S31", "S32")
TWO_PORT_SPARAMS = ("S11", "S22", "S21")
METADATA_STORAGE = 'both'  # Select 'local', 'remote', or 'both'.


def _measurement_definitions(ports, phase_sparams):
    if type(ports) is not int or ports not in (2, 3):
        raise ValueError('ports must be 2 or 3.')

    sparams = THREE_PORT_SPARAMS if ports == 3 else TWO_PORT_SPARAMS
    if phase_sparams is None:
        phase_sparams = TWO_PORT_SPARAMS if ports == 2 else ()
    else:
        phase_sparams = tuple(phase_sparams)

    invalid_phase_params = set(phase_sparams) - set(sparams)
    if invalid_phase_params:
        raise ValueError(
            f'Phase parameters must be selected from {sparams}; '
            f'invalid: {sorted(invalid_phase_params)}.'
        )

    definitions = [
        {
            'name': f'{sparam}_magnitude',
            'sparam': sparam,
            'format': 'mlogarithmic',
            'kind': 'magnitude',
        }
        for sparam in sparams
    ]
    definitions.extend(
        {
            'name': f'{sparam}_phase',
            'sparam': sparam,
            'format': 'PHASe',
            'kind': 'phase',
        }
        for sparam in phase_sparams
    )
    return sparams, phase_sparams, definitions


def configure_pnax(
    pna,
    ports=3,
    dut_no=1,
    calibration_file=None,
    nop=801,
    fstart=15e9,
    fstop=40e9,
    power_dbm=-30,
    bandwidth_hz=10e3,
    averaging=True,
    average_count=3,
    smoothing=True,
    smoothing_aperture=1.0,
    phase_sparams=None,
):
    """Configure the PNA-X using the FDTRX notebook's measurement settings.

    For two ports, S11, S22, and S21 magnitude and phase are configured by
    default. Pass phase_sparams=() to disable phase or select specific traces.
    """
    sparams, phase_sparams, definitions = _measurement_definitions(
        ports, phase_sparams
    )
    if ports == 2 and not calibration_file:
        raise ValueError('A calibration_file is required for two-port mode.')

    pna.reset()
    time.sleep(3)
    pna.setFsweep(
        nop=nop,
        fstart=fstart,
        fstop=fstop,
        sgen='step',
        stype='linear',
        stime=1,
        averState=int(averaging),
        averCount=average_count,
    )
    pna.instr.write(f':sense1:bandwidth {bandwidth_hz}')
    pna.instr.write(f':source1:power {power_dbm}')
    pna.displayFreq(1)
    pna.clearMeas()

    for index, measurement in enumerate(definitions, start=1):
        name = measurement['name']
        sparam = measurement['sparam']
        pna.instr.write(f':calc1:par:define "{name}","{sparam}"')
        pna.instr.write(f':calc1:meas{index}:format {measurement["format"]}')
        if smoothing:
            pna.instr.write(':calc1:smoothing:state 1')
            pna.instr.write(
                f':calc1:smoothing:aperture {smoothing_aperture}'
            )
        pna.instr.write(f':display:window{index}:state 1')
        pna.instr.write(
            f':display:window{index}:trace{index}:feed "{name}"'
        )
        pna.instr.write(
            f':display:window{index}:trace{index}:y:scale:auto'
        )
        pna.instr.write(f':display:window{index}:title:state 1')
        unit = 'dB' if measurement['kind'] == 'magnitude' else 'deg'
        pna.instr.write(
            f':display:window{index}:title:data "{sparam} [{unit}] DUT{dut_no}"'
        )

    if calibration_file:
        pna.instr.write(f':MMEMory:LOAD:CSTate "{calibration_file}"')
        time.sleep(5)

    pna.setOutState(1)
    time.sleep(1)
    return {
        'ports': ports,
        'sparams': list(sparams),
        'phase_sparams': list(phase_sparams),
        'measurements': definitions,
        'nop': nop,
        'fstart_Hz': fstart,
        'fstop_Hz': fstop,
        'power_dBm': power_dbm,
        'bandwidth_Hz': bandwidth_hz,
        'averaging': bool(averaging),
        'average_count': average_count,
        'smoothing': bool(smoothing),
        'smoothing_aperture': smoothing_aperture,
        'calibration_file': calibration_file,
    }


def _pnax_path(directory, filename):
    normalized_directory = directory.rstrip('/\\')
    return f'{normalized_directory}/{filename}'


def _save_pnax_csv(pna, path, data_format):
    pna.instr.write(
        f':MMEMory:STORe:data "{path}","CSV Formatted Data",'
        f'"Displayed","{data_format}",-1'
    )
    time.sleep(0.5)


def _save_pnax_screenshot(pna, path):
    pna.instr.write(':hcopy:item:AWINdow:state 1')
    pna.instr.write(f':hcopy:file "{path}"')
    time.sleep(0.5)


def _save_metadata(
    pna,
    metadata,
    filename,
    storage,
    local_data_path,
    pnax_data_path,
):
    if storage not in ('local', 'remote', 'both'):
        raise ValueError("metadata_storage must be 'local', 'remote', or 'both'.")

    local_path = None
    remote_path = None
    if storage in ('local', 'both'):
        if not local_data_path:
            raise ValueError('local_data_path is required for local metadata.')
        os.makedirs(local_data_path, exist_ok=True)
        local_path = os.path.join(local_data_path, f'{filename}.json')
    if storage in ('remote', 'both'):
        remote_path = _pnax_path(pnax_data_path, f'{filename}.json')

    metadata['metadata_paths'] = {
        'local': local_path,
        'pnax': remote_path,
    }
    if local_path:
        metadata['metadata_path'] = local_path

    payload = json.dumps(metadata, indent=2).encode('utf-8')
    if local_path:
        with open(local_path, 'wb') as metadata_file:
            metadata_file.write(payload)
    if remote_path:
        pna.instr.write_binary_values(
            f':MMEMory:DATA "{remote_path}",',
            bytearray(payload),
            datatype='B',
            header_fmt='ieee',
        )
    return metadata['metadata_paths']


def _validate_bank_range(start, stop, step):
    if any(type(value) is not int for value in (start, stop, step)):
        raise ValueError('Bank start, stop, and step must be integers.')
    if not 0 <= start <= stop <= 0x1FF:
        raise ValueError('Bank range must be within 0..511, with start <= stop.')
    if step <= 0:
        raise ValueError('Bank step must be greater than zero.')


def sweep_bank(
    ris,
    pna,
    pnax_data_path,
    start=0,
    stop=0x1FF,
    step=1,
    wait_s=4.0,
    dut_no=1,
    local_data_path='./metadata',
    cross_switch='current',
    measurement_config=None,
    metadata_storage=None,
):
    """Sweep bank values inclusively and save PNA-X data and local metadata.

    The PNA-X data directory must already exist on the instrument.
    Metadata is selected with METADATA_STORAGE or metadata_storage.
    """
    _validate_bank_range(start, stop, step)
    if metadata_storage is None:
        metadata_storage = METADATA_STORAGE
    if cross_switch not in ('current', '01', '10'):
        raise ValueError("cross_switch must be 'current', '01', or '10'.")
    if metadata_storage not in ('local', 'remote', 'both'):
        raise ValueError("metadata_storage must be 'local', 'remote', or 'both'.")
    if (
        not isinstance(wait_s, (int, float))
        or not math.isfinite(wait_s)
        or wait_s < 0
    ):
        raise ValueError('wait_s must be a finite, non-negative number.')

    if cross_switch == '01':
        ris.set_cross_switch_01()
    elif cross_switch == '10':
        ris.set_cross_switch_10()

    if measurement_config is None:
        measurement_config = {
            'ports': 3,
            'sparams': list(THREE_PORT_SPARAMS),
            'phase_sparams': [],
        }

    banks = range(start, stop + 1, step)
    total = len(banks)
    all_metadata = []

    for index, bank in enumerate(banks, start=1):
        ris.write_bank(bank)
        time.sleep(wait_s)

        timestamp = pna.getTimestamp()
        filename = (
            f'ris_DUT{dut_no}_{cross_switch}_BANK{bank:03d}_{timestamp}'
        )
        files = {
            'magnitude_csv': _pnax_path(
                pnax_data_path, f'{filename}_magnitude.csv'
            )
        }
        _save_pnax_csv(pna, files['magnitude_csv'], 'DB')

        if measurement_config.get('phase_sparams'):
            files['phase_csv'] = _pnax_path(
                pnax_data_path, f'{filename}_phase.csv'
            )
            _save_pnax_csv(pna, files['phase_csv'], 'PHASe')

        files['screenshot'] = _pnax_path(
            pnax_data_path, f'{filename}.png'
        )
        _save_pnax_screenshot(pna, files['screenshot'])

        metadata = {
            'dut_no': dut_no,
            'timestamp': datetime.now().isoformat(),
            'point': index,
            'total_points': total,
            'bank': bank,
            'cross_switch': cross_switch,
            'measurement_config': measurement_config,
            'files': files,
        }
        _save_metadata(
            pna=pna,
            metadata=metadata,
            filename=filename,
            storage=metadata_storage,
            local_data_path=local_data_path,
            pnax_data_path=pnax_data_path,
        )
        all_metadata.append(metadata)

    return all_metadata


def sweep_all(
    ris,
    pna,
    pnax_data_path,
    start=0,
    stop=0x1FF,
    step=1,
    wait_s=4.0,
    dut_no=1,
    local_data_path='./metadata',
    measurement_config=None,
    metadata_storage=None,
):
    """Sweep every bank value for cross-switch positions 01 and 10."""
    if metadata_storage is None:
        metadata_storage = METADATA_STORAGE
    all_metadata = []
    for cross_switch in ('01', '10'):
        all_metadata.extend(
            sweep_bank(
                ris=ris,
                pna=pna,
                pnax_data_path=pnax_data_path,
                start=start,
                stop=stop,
                step=step,
                wait_s=wait_s,
                dut_no=dut_no,
                local_data_path=local_data_path,
                cross_switch=cross_switch,
                measurement_config=measurement_config,
                metadata_storage=metadata_storage,
            )
        )
    return all_metadata
