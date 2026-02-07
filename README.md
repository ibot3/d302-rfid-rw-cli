# D302 RFID (125kHz) Reader/Writer

Device: **D302 EM Card Encoder** (often appears as a CH340/CH341 USB-Serial adapter).

Protocol reference: `d302_protocol.txt`

## Install

```bash
python3 -m pip install -r requirements.txt
```

## Usage

Probe / HELLO:

```bash
python3 d302_cli.py probe --port /dev/ttyUSB0
```

Read card id (5 bytes):

```bash
python3 d302_cli.py read
```

Write card id (5 bytes):

```bash
python3 d302_cli.py write --hexid 0102030405
```

Write-protect card (WARNING: permanent for supported cards):

```bash
python3 d302_cli.py write --hexid 0102030405 --read-only
```

Interactive mode:

```bash
python3 d302_cli.py interactive
```

## Serial settings

Default is `4800 8N1`, DTR off, RTS off, and a ~500ms delay after opening the port.
You can override with `--baudrate` and `--open-delay`.
