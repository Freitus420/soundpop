"""Leitura de sessoes de audio e nivel (pico) em tempo real."""

from PySide6.QtCore import QFileInfo
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFileIconProvider

from pycaw.constants import AudioDeviceState, ERole
from pycaw.pycaw import AudioUtilities, IAudioMeterInformation

_icon_provider = None
_icon_cache = {}


def icon_for_exe(exe_path):
    if not exe_path:
        return QIcon()
    global _icon_provider
    if _icon_provider is None:
        _icon_provider = QFileIconProvider()
    key = exe_path.lower()
    if key in _icon_cache:
        return _icon_cache[key]
    icon = _icon_provider.icon(QFileInfo(exe_path))
    _icon_cache[key] = icon
    return icon


class AppEntry:
    """Um aplicativo, suas sessoes de audio e o nivel atual."""

    def __init__(
        self,
        name,
        process_name,
        icon,
        volumes,
        meters,
        volume,
        muted,
    ):
        self.name = name
        self.process_name = process_name
        self.icon = icon
        self.volumes = volumes
        self.meters = meters
        self.volume = volume
        self.muted = muted
        self.peak = 0.0
        self.level = 0.0

    def set_volume(self, value):
        self.apply_state(value, False)

    def apply_state(self, volume, muted):
        self.volume = max(0.0, min(1.0, float(volume)))
        self.muted = bool(muted)
        for simple in self.volumes:
            try:
                simple.SetMasterVolume(self.volume, None)
                simple.SetMute(self.muted, None)
            except Exception:
                pass

    def set_muted(self, muted):
        self.muted = bool(muted)
        for simple in self.volumes:
            try:
                simple.SetMute(self.muted, None)
            except Exception:
                pass

    def toggle_mute(self):
        self.set_muted(not self.muted)

    def read_peak(self):
        if self.muted:
            return 0.0
        peak = 0.0
        for meter in self.meters:
            try:
                value = meter.GetPeakValue()
            except Exception:
                continue
            if value > peak:
                peak = value
        return max(0.0, min(1.0, peak))

    def update_level(self):
        raw = self.read_peak()
        self.peak = raw
        if raw >= self.level:
            self.level = raw
        else:
            self.level *= 0.82
            if self.level < 0.003:
                self.level = 0.0


def collect_entries():
    """Le as sessoes ativas, agrupa por processo e cria os medidores."""
    try:
        sessions = AudioUtilities.GetAllSessions()
    except Exception:
        return []

    grouped = {}
    for session in sessions:
        process = session.Process
        if not process:
            continue
        try:
            process_name = process.name()
            exe_path = process.exe()
            simple = session.SimpleAudioVolume
            volume = simple.GetMasterVolume()
            muted = simple.GetMute()
        except Exception:
            continue

        meter = None
        try:
            meter = session._ctl.QueryInterface(IAudioMeterInformation)
        except Exception:
            meter = None

        key = process_name.lower()
        if key not in grouped:
            grouped[key] = AppEntry(
                name=process_name.rsplit(".", 1)[0],
                process_name=process_name,
                icon=icon_for_exe(exe_path),
                volumes=[],
                meters=[],
                volume=volume,
                muted=muted,
            )
        grouped[key].volumes.append(simple)
        if meter is not None:
            grouped[key].meters.append(meter)

    return sorted(grouped.values(), key=lambda entry: entry.name.lower())


class OutputDevice:
    def __init__(self, device_id, name, is_default=False):
        self.id = device_id
        self.name = name
        self.is_default = is_default

    @property
    def short_name(self):
        name = self.name.strip()
        if len(name) > 26:
            name = name[:25] + "..."
        return name


def _is_output_device(device):
    try:
        return AudioUtilities.GetEndpointDataFlow(device.id) == "eRender"
    except Exception:
        return str(device.id).startswith("{0.0.0.")


def current_default_output_id():
    try:
        speakers = AudioUtilities.GetSpeakers()
        return getattr(speakers, "id", None)
    except Exception:
        return None


def list_output_devices():
    """Lista as saidas de audio ativas (render) do Windows."""
    try:
        devices = AudioUtilities.GetAllDevices()
    except Exception:
        return []
    default_id = current_default_output_id()
    result = []
    seen = set()
    for device in devices:
        try:
            if device.state != AudioDeviceState.Active:
                continue
            if not _is_output_device(device):
                continue
            if device.id in seen:
                continue
            seen.add(device.id)
            name = str(device.FriendlyName or "Audio output").strip()
            result.append(OutputDevice(device.id, name, device.id == default_id))
        except Exception:
            continue
    result.sort(key=lambda item: (not item.is_default, item.name.lower()))
    return result


def set_default_output(device_id):
    """Define a saida padrao para console, multimidia e comunicacao."""
    try:
        AudioUtilities.SetDefaultDevice(
            device_id,
            roles=[
                ERole.eConsole,
                ERole.eMultimedia,
                ERole.eCommunications,
            ],
        )
        return True, ""
    except Exception as exc:
        return False, str(exc)


def get_master_state():
    """Retorna (volume 0..1, mudo) do volume principal da saida padrao."""
    try:
        endpoint = AudioUtilities.GetSpeakers().EndpointVolume
        volume = float(endpoint.GetMasterVolumeLevelScalar())
        muted = bool(endpoint.GetMute())
        return max(0.0, min(1.0, volume)), muted
    except Exception:
        return None


def set_master_volume(value):
    """Ajusta o volume principal (0..1) da saida padrao do Windows."""
    try:
        volume = max(0.0, min(1.0, float(value)))
        endpoint = AudioUtilities.GetSpeakers().EndpointVolume
        endpoint.SetMasterVolumeLevelScalar(volume, None)
        return True, ""
    except Exception as exc:
        return False, str(exc)


def set_master_muted(muted):
    """Muta/desmuta o volume principal da saida padrao do Windows."""
    try:
        endpoint = AudioUtilities.GetSpeakers().EndpointVolume
        endpoint.SetMute(1 if muted else 0, None)
        return True, ""
    except Exception as exc:
        return False, str(exc)
