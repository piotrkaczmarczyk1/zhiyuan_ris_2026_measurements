"""RIS sweeps coordinated with PNA-X measurements."""

import json
import math
import os
import time
from datetime import datetime


THREE_PORT_SPARAMS = ("S11", "S22", "S33", "S21", "S31", "S32")
TWO_PORT_SPARAMS = ("S11", "S22", "S21")
METADATA_STORAGE = 'both'  # Select 'local', 'remote', or 'both'.
PNAX_TRANSFER = 'both'  # Select 'csv', 'png', 'both', or 'none'.


def _measurement_definitions(ports):
    if type(ports) is not int or ports not in (2, 3):
        raise ValueError('ports must be 2 or 3.')

    sparams = THREE_PORT_SPARAMS if ports == 3 else TWO_PORT_SPARAMS
    definitions = [
        {
            'name': f'{sparam}_magnitude',
            'sparam': sparam,
            'format': 'mlogarithmic',
        }
        for sparam in sparams
    ]
    return sparams, definitions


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
):
    """Configure PNA-X measurements using the FDTRX notebook's settings.

    The CSV export stores both dB magnitude and phase in degrees for every
    displayed S-parameter.
    """
    sparams, definitions = _measurement_definitions(ports)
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
        pna.instr.write(
            f':display:window{index}:title:data "{sparam} [dB] DUT{dut_no}"'
        )

    if calibration_file:
        pna.instr.write(f':MMEMory:LOAD:CSTate "{calibration_file}"')
        time.sleep(5)

    pna.setOutState(1)
    time.sleep(1)
    return {
        'ports': ports,
        'sparams': list(sparams),
        'csv_components': ['DB', 'DEG'],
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
    """Save displayed traces; DB format exports magnitude and phase columns."""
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


def _download_pnax_file(pna, remote_path, local_data_path):
    filename = remote_path.replace('\\', '/').rsplit('/', 1)[-1]
    local_path = os.path.join(local_data_path, filename)
    original_timeout = pna.instr.timeout
    try:
        if original_timeout is not None:
            pna.instr.timeout = max(original_timeout, 60000)
        payload = pna.instr.query_binary_values(
            f':MMEMory:DATA? "{remote_path}"',
            datatype='B',
            container=bytes,
            header_fmt='ieee',
        )
    finally:
        pna.instr.timeout = original_timeout

    with open(local_path, 'wb') as local_file:
        local_file.write(payload)
    return local_path


def _validate_pnax_transfer(transfer):
    if transfer not in ('csv', 'png', 'both', 'none'):
        raise ValueError("pnax_transfer must be 'csv', 'png', 'both', or 'none'.")


def _validate_bank_range(start, stop, step):
    if any(type(value) is not int for value in (start, stop, step)):
        raise ValueError('Bank start, stop, and step must be integers.')
    if not 0 <= start <= stop <= 0x1FF:
        raise ValueError('Bank range must be within 0..511, with start <= stop.')
    if step <= 0:
        raise ValueError('Bank step must be greater than zero.')


def _create_run_context(local_data_path, dut_no):
    started_at = datetime.now()
    run_id = f'IC{dut_no:02d}_{started_at:%Y%m%d_%H%M%S_%f}'
    run_directory = os.path.join(local_data_path, run_id)
    os.makedirs(run_directory, exist_ok=False)
    return {
        'run_id': run_id,
        'started_at': started_at.isoformat(),
        'directory': run_directory,
    }


def sweep_bank(
    ris,
    pna,
    pnax_data_path,
    start=0,
    stop=0x1FF,
    step=1,
    wait_s=4.0,
    dut_no=1,
    local_data_path='./data/ris',
    cross_switch='current',
    measurement_config=None,
    metadata_storage=None,
    pnax_transfer=None,
    _run_context=None,
):
    """Sweep bank values inclusively into a new IC-and-date data folder.

    The PNA-X data directory must already exist on the instrument.
    Metadata is selected with METADATA_STORAGE or metadata_storage.
    """
    _validate_bank_range(start, stop, step)
    if metadata_storage is None:
        metadata_storage = METADATA_STORAGE
    if pnax_transfer is None:
        pnax_transfer = PNAX_TRANSFER
    _validate_pnax_transfer(pnax_transfer)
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

    if _run_context is None:
        os.makedirs(local_data_path, exist_ok=True)
        _run_context = _create_run_context(local_data_path, dut_no)

    if cross_switch == '01':
        ris.set_cross_switch_01()
    elif cross_switch == '10':
        ris.set_cross_switch_10()

    if measurement_config is None:
        measurement_config = {
            'ports': 3,
            'sparams': list(THREE_PORT_SPARAMS),
            'csv_components': ['DB', 'DEG'],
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
            'sparams_csv': _pnax_path(pnax_data_path, f'{filename}.csv')
        }
        _save_pnax_csv(pna, files['sparams_csv'], 'DB')

        files['screenshot'] = _pnax_path(
            pnax_data_path, f'{filename}.png'
        )
        _save_pnax_screenshot(pna, files['screenshot'])
        if pnax_transfer in ('csv', 'both'):
            files['local_sparams_csv'] = _download_pnax_file(
                pna, files['sparams_csv'], _run_context['directory']
            )
        if pnax_transfer in ('png', 'both'):
            files['local_screenshot'] = _download_pnax_file(
                pna, files['screenshot'], _run_context['directory']
            )

        metadata = {
            'dut_no': dut_no,
            'run_id': _run_context['run_id'],
            'run_started_at': _run_context['started_at'],
            'local_run_directory': _run_context['directory'],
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
            local_data_path=_run_context['directory'],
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
    local_data_path='./data/ris',
    measurement_config=None,
    metadata_storage=None,
    pnax_transfer=None,
):
    """Sweep every bank value for cross-switch positions 01 and 10."""
    if metadata_storage is None:
        metadata_storage = METADATA_STORAGE
    if pnax_transfer is None:
        pnax_transfer = PNAX_TRANSFER
    _validate_pnax_transfer(pnax_transfer)
    _validate_bank_range(start, stop, step)
    if metadata_storage not in ('local', 'remote', 'both'):
        raise ValueError("metadata_storage must be 'local', 'remote', or 'both'.")

    os.makedirs(local_data_path, exist_ok=True)
    run_context = _create_run_context(local_data_path, dut_no)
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
                pnax_transfer=pnax_transfer,
                _run_context=run_context,
            )
        )
    return all_metadata
