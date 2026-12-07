# Optional hardware integrations

Wildlife Sentinel is a software project. Nothing in this folder is needed to run, test or
evaluate it, and the paper makes no hardware claims. These files are kept for live demos only.

| File | What it does |
| --- | --- |
| `hardware_listener.py` | Polls unresolved HIGH/CRITICAL alerts from the backend and sends `SAFE`, `CAR` or `PERSON` to an ESP32 over USB serial (115200 baud). |
| `start_hardware.bat` | Windows launcher for the listener. Run it from anywhere; it changes to the repository root. |
| `requirements.txt` | `pyserial`, needed only by the listener. Install with `pip install -r optional/hardware/requirements.txt`. |

The listener reads `.env` from the repository root. Its tests are in
`tests/test_optional_hardware.py` and replace the serial port with a fake, so they run without
hardware or `pyserial`.

To remove hardware support completely, delete this folder, `tests/test_optional_hardware.py`
and the "Optional Hardware Integrations" section of the main README.
