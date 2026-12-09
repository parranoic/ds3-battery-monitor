"""Read the DsHidMini device properties through Windows SetupAPI.

The discovery and property definitions are adapted from the upstream DsHidMini
SDK and ControlApp. See licenses/DsHidMini.txt for attribution.
"""

import ctypes as ct
from ctypes import wintypes as win
import re
from collections.abc import Iterator
from uuid import UUID

from .battery import normalize_dshidmini
from .models import ConnectionType, Controller


class GUID(ct.Structure):
    _fields_ = [
        ("Data1", ct.c_uint32),
        ("Data2", ct.c_uint16),
        ("Data3", ct.c_uint16),
        ("Data4", ct.c_ubyte * 8),
    ]


class DEVPROPKEY(ct.Structure):
    _fields_ = [("fmtid", GUID), ("pid", ct.c_uint32)]


class SP_DEVINFO_DATA(ct.Structure):
    _fields_ = [
        ("cbSize", ct.c_uint32),
        ("ClassGuid", GUID),
        ("DevInst", ct.c_uint32),
        ("Reserved", ct.c_size_t),
    ]


DSHIDMINI_INTERFACE = GUID.from_buffer_copy(UUID("16f3fe42-b710-4f67-b6ee-9a8d249c9ce5").bytes_le)
DSHIDMINI_PROPERTY_SET = GUID.from_buffer_copy(UUID("3fecf510-cc94-4fbe-8839-738201f84d59").bytes_le)
BATTERY_PROPERTY = DEVPROPKEY(DSHIDMINI_PROPERTY_SET, 2)
DEVICE_TYPE_PROPERTY = DEVPROPKEY(DSHIDMINI_PROPERTY_SET, 12)
DEVICE_TYPE_SIXAXIS = 1
WINDOWS_DEVICE_PROPERTIES = GUID.from_buffer_copy(UUID("a45c254e-df1c-4efd-8020-67d146a850e0").bytes_le)
WINDOWS_DRIVER_PROPERTIES = GUID.from_buffer_copy(UUID("a8b865dd-2e3d-4094-ad97-e593a70c75d6").bytes_le)
SERVICE_PROPERTY = DEVPROPKEY(WINDOWS_DEVICE_PROPERTIES, 6)
DRIVER_VERSION_PROPERTY = DEVPROPKEY(WINDOWS_DRIVER_PROPERTIES, 3)

PRESENT = 0x02
ALL_CLASSES = 0x04
DEVICE_INTERFACE = 0x10
INVALID_HANDLE_VALUE = ct.c_void_p(-1).value
ERROR_NO_MORE_ITEMS = 259
ERROR_NO_SUCH_DEVINST = 0xE000020B
ERROR_NOT_FOUND = 1168
ERROR_INVALID_DATA = 13
ERROR_NOT_SUPPORTED = 50
DEVPROP_TYPE_BYTE = 0x03
DEVPROP_TYPE_STRING = 0x12
MAX_DEVICE_ID_LEN = 200

DS3_USB_ID = r"USB\VID_054C&PID_0268"
DS3_BLUETOOTH_ID = r"BTHPS3BUS\{53F88889-1AAF-4353-A047-556B69EC6DA6}"
VID_PID = re.compile(r"(?:^|[\\&])VID_([0-9A-F]{4})&PID_([0-9A-F]{4})(?:[\\&]|$)", re.IGNORECASE)
DRIVER_DIAGNOSTIC = "Windows detected a DualShock 3-compatible device. Install DsHidMini v3 to read its battery."


def _ds3_transport(instance_id: str, device_type: int | None) -> ConnectionType | None:
    # Explicit non-SIXAXIS types include navigation controllers and adapters.
    # For older versions without the property, use exact physical hardware IDs.
    if device_type not in (None, DEVICE_TYPE_SIXAXIS):
        return None
    hardware_id = instance_id.rpartition("\\")[0].upper()
    if hardware_id == DS3_USB_ID:
        return "USB"
    if hardware_id in (DS3_BLUETOOTH_ID, DS3_BLUETOOTH_ID + "&DEV&VID_054C&PID_0268"):
        return "Bluetooth"
    if device_type == DEVICE_TYPE_SIXAXIS:
        bus, _, _ = hardware_id.partition("\\")
        if bus == "USB":
            return "USB"
        if bus == "BTHPS3BUS":
            return "Bluetooth"
        return "Unknown"
    return None


def _vendor_product(instance_id: str) -> tuple[str | None, str | None]:
    match = VID_PID.search(instance_id)
    return (match[1].upper(), match[2].upper()) if match else (None, None)


def _last_error() -> int:
    return ct.get_last_error() & 0xFFFFFFFF


class WindowsMonitor:
    name = "DsHidMini / Windows SetupAPI"
    demo = False

    def __init__(self) -> None:
        setup = ct.WinDLL("setupapi.dll", use_last_error=True)
        device_info_pointer = ct.POINTER(SP_DEVINFO_DATA)
        dword_pointer = ct.POINTER(win.DWORD)

        self._get_devices = setup.SetupDiGetClassDevsW
        self._get_devices.argtypes = [ct.POINTER(GUID), win.LPCWSTR, win.HWND, win.DWORD]
        self._get_devices.restype = win.HANDLE

        self._next_device = setup.SetupDiEnumDeviceInfo
        self._next_device.argtypes = [win.HANDLE, win.DWORD, device_info_pointer]
        self._next_device.restype = win.BOOL

        self._instance_id = setup.SetupDiGetDeviceInstanceIdW
        self._instance_id.argtypes = [win.HANDLE, device_info_pointer, win.LPWSTR, win.DWORD, dword_pointer]
        self._instance_id.restype = win.BOOL

        self._get_property = setup.SetupDiGetDevicePropertyW
        self._get_property.argtypes = [
            win.HANDLE, device_info_pointer, ct.POINTER(DEVPROPKEY), dword_pointer,
            ct.c_void_p, win.DWORD, dword_pointer, win.DWORD,
        ]
        self._get_property.restype = win.BOOL

        self._destroy_devices = setup.SetupDiDestroyDeviceInfoList
        self._destroy_devices.argtypes = [win.HANDLE]
        self._destroy_devices.restype = win.BOOL

    def _devices(self, class_guid, enumerator: str | None, flags: int) -> Iterator[tuple[int, SP_DEVINFO_DATA, str]]:
        handle = self._get_devices(class_guid, enumerator, None, flags | PRESENT)
        if handle == INVALID_HANDLE_VALUE:
            raise ct.WinError(_last_error())

        try:
            index = 0
            while True:
                info = SP_DEVINFO_DATA(cbSize=ct.sizeof(SP_DEVINFO_DATA))
                if not self._next_device(handle, index, ct.byref(info)):
                    error = _last_error()
                    if error == ERROR_NO_MORE_ITEMS:
                        break
                    raise ct.WinError(error)
                index += 1

                buffer = ct.create_unicode_buffer(MAX_DEVICE_ID_LEN)
                if self._instance_id(handle, ct.byref(info), buffer, len(buffer), None):
                    yield handle, info, buffer.value
                    continue
                error = _last_error()
                if error != ERROR_NO_SUCH_DEVINST:
                    raise ct.WinError(error)
        finally:
            self._destroy_devices(handle)

    def _byte_property(self, handle: int, info: SP_DEVINFO_DATA, key: DEVPROPKEY) -> int | None:
        prop_type = win.DWORD()
        value = ct.c_ubyte()
        size = win.DWORD()
        found = self._get_property(
            handle, ct.byref(info), ct.byref(key), ct.byref(prop_type),
            ct.byref(value), ct.sizeof(value), ct.byref(size), 0,
        )
        if found and prop_type.value == DEVPROP_TYPE_BYTE and size.value == ct.sizeof(value):
            return value.value
        if found:
            raise OSError("Windows returned an unexpected data type for a DsHidMini property.")
        error = _last_error()
        if error not in (ERROR_NOT_FOUND, ERROR_NO_SUCH_DEVINST, ERROR_INVALID_DATA, ERROR_NOT_SUPPORTED):
            raise ct.WinError(error)
        return None

    def _text_property(self, handle: int, info: SP_DEVINFO_DATA, key: DEVPROPKEY) -> str | None:
        prop_type = win.DWORD()
        value = ct.create_unicode_buffer(256)
        size = win.DWORD()
        found = self._get_property(
            handle, ct.byref(info), ct.byref(key), ct.byref(prop_type),
            ct.byref(value), ct.sizeof(value), ct.byref(size), 0,
        )
        if found and prop_type.value == DEVPROP_TYPE_STRING:
            return value.value.strip() or None
        return None

    def _driver_name(self, handle: int, info: SP_DEVINFO_DATA, name: str) -> str:
        version = self._text_property(handle, info, DRIVER_VERSION_PROPERTY)
        return f"{name} {version}" if version else name

    def scan(self) -> tuple[Controller, ...]:
        readings: dict[str, Controller] = {}
        managed_devices: set[str] = set()
        for handle, info, instance_id in self._devices(ct.byref(DSHIDMINI_INTERFACE), None, DEVICE_INTERFACE):
            key = instance_id.casefold()
            if key in managed_devices:
                continue
            managed_devices.add(key)
            device_type_error = None
            try:
                device_type = self._byte_property(handle, info, DEVICE_TYPE_PROPERTY)
            except OSError as error:
                device_type_error = str(error)
                device_type = None
            transport = _ds3_transport(instance_id, device_type)
            if transport is None:
                continue
            diagnostic = device_type_error
            try:
                raw_status = self._byte_property(handle, info, BATTERY_PROPERTY)
            except OSError as error:
                raw_status = None
                diagnostic = f"Could not read the DsHidMini battery property. {error}"
            state = normalize_dshidmini(raw_status)
            if not diagnostic and state.level == "unknown" and not state.charging:
                if raw_status in (None, 0x00):
                    diagnostic = "Waiting for battery data from DsHidMini. Wake or reconnect the controller."
                else:
                    diagnostic = f"DsHidMini reported an unrecognized battery value (0x{raw_status:02X})."
            vendor_id, product_id = _vendor_product(instance_id)
            readings[key] = Controller(
                id=key, name="DualShock 3 / SIXAXIS" if device_type is not None else "DualShock 3-compatible device",
                connection_type=transport, connection_status="connected",
                driver=self._driver_name(handle, info, "DsHidMini"), backend=self.name,
                vendor_id=vendor_id, product_id=product_id, device_instance_path=instance_id,
                battery_level=state.level, approximate_percentage=state.percentage,
                charging=state.charging, fully_charged=state.fully_charged,
                raw_battery_status=raw_status, diagnostic=diagnostic,
            )

        for enumerator in ("USB", "BTHPS3BUS"):
            for handle, info, instance_id in self._devices(None, enumerator, ALL_CLASSES):
                key = instance_id.casefold()
                transport = _ds3_transport(instance_id, None)
                if key in managed_devices or key in readings or transport is None:
                    continue
                vendor_id, product_id = _vendor_product(instance_id)
                driver = self._text_property(handle, info, SERVICE_PROPERTY) or "Unknown Windows driver"
                readings[key] = Controller(
                    id=key, name="DualShock 3-compatible device",
                    connection_type=transport, connection_status="driver-error",
                    driver=self._driver_name(handle, info, driver), backend="Windows SetupAPI (detection only)",
                    vendor_id=vendor_id, product_id=product_id, device_instance_path=instance_id,
                    diagnostic=DRIVER_DIAGNOSTIC,
                )
        return tuple(readings[key] for key in sorted(readings))

