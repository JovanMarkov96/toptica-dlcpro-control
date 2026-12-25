# Manual Command Audit

## Source

Primary reference: **toptica-lasersdk** — Toptica's official open-source Python
SDK, available at `https://github.com/TopticaPhotonics/toptica-lasersdk-pyserial`.

The SDK exposes a JSON-RPC parameter tree via `Client.get(path)`,
`Client.set(path, value)`, and `Client.exec(path)`.  All parameter paths used
in this driver were derived from:

1. The SDK source code (parameter path examples in tests and docs).
2. The DLC pro Operating Instructions — section on the programmable interface
   and module-by-module parameter tables.
3. Cross-validation against the `toptica.lasersdk.dlcpro` high-level module,
   which wraps the same JSON-RPC tree.

Vendor manuals are stored locally in `docs/vendor_manuals/` and excluded from
version control.

---

## Parameter Path Conventions

All paths follow the pattern:

```
[{laser_prefix}:]{subsystem}:{parameter}
```

- `laser_prefix` defaults to `laser1`; use `laser2` on dual-channel units.
- System-level paths (`system:...`) have no laser prefix.
- Module paths are nested under `dl` (diode laser head), e.g.
  `laser1:dl:tc:temp-act`.

---

## Subsystem Audit

### System

| Parameter | Path | Source | Notes |
|-----------|------|--------|-------|
| Uptime string | `system:uptime:txt` | SDK examples | Used as identity probe |
| Firmware version | `system:firmware:version` | SDK examples | — |
| Serial number | `system:serial-number` | SDK source | — |

### Temperature Controller — DTC 110

| Parameter | Path | Source | Notes |
|-----------|------|--------|-------|
| Actual temperature | `laser1:dl:tc:temp-act` | SDK + manual §TempControl | Read-only |
| Temperature setpoint | `laser1:dl:tc:temp-set` | SDK + manual | Writable; range enforced ±50–100 °C by API |
| TEC enabled | `laser1:dl:tc:enabled` | SDK source | Boolean |
| TEC status | `laser1:dl:tc:status` | SDK source | Integer status register |
| TC PID P-gain | `laser1:dl:tc:pid:p-gain` | Inferred from naming | Needs hardware verification |
| Temperature limits | `laser1:dl:tc:temp-min/max` | Inferred | Needs hardware verification |

### Current Controller — DCC 110

| Parameter | Path | Source | Notes |
|-----------|------|--------|-------|
| Actual current | `laser1:dl:cc:current-act` | SDK + manual §CurrControl | Read-only, mA |
| Current setpoint | `laser1:dl:cc:current-set` | SDK + manual | Writable; ≥ 0 mA enforced |
| CC enabled | `laser1:dl:cc:enabled` | SDK source | Boolean |
| Current limit | `laser1:dl:cc:current-limit` | Inferred | Needs hardware verification |
| Modulation enabled | `laser1:dl:cc:mod:enabled` | Inferred | Needs hardware verification |
| Modulation amplitude | `laser1:dl:cc:mod:amplitude` | Inferred | Needs hardware verification |

### Emission / Main Controller — DC 110

| Parameter | Path | Source | Notes |
|-----------|------|--------|-------|
| Emission state | `laser1:dl:emission` | SDK source | Read |
| Emission on | `laser1:dl:emission:on` | SDK source | exec() command |
| Emission off | `laser1:dl:emission:off` | SDK source | exec() command |
| Key switch | `laser1:keyswitch` | SDK source | Boolean, read-only |
| Interlock | `laser1:interlock` | SDK source | Boolean, read-only |

### Scan Controller — SC 110

| Parameter | Path | Source | Notes |
|-----------|------|--------|-------|
| Scan enabled | `laser1:scan:enabled` | SDK source | Boolean |
| Scan frequency | `laser1:scan:frequency` | SDK source | Hz, > 0 enforced |
| Scan amplitude | `laser1:scan:amplitude` | SDK source | V, ≥ 0 enforced |
| Scan offset | `laser1:scan:offset` | SDK source | V |
| Scan shape | `laser1:scan:shape` | SDK source | "TRI" / "SIN" / "SAW" — needs firmware confirmation |

### Lock Controller — FALC 110

| Parameter | Path | Source | Notes |
|-----------|------|--------|-------|
| Lock enabled | `laser1:lock:enabled` | Inferred from SDK naming | Requires FALC 110 installed |
| Error signal | `laser1:lock:signal-act` | Inferred | Needs hardware verification |
| PID P-gain | `laser1:lock:pid:p-gain` | Inferred | Needs hardware verification |
| PID I-time | `laser1:lock:pid:i-time` | Inferred | Needs hardware verification |
| PID D-time | `laser1:lock:pid:d-time` | Inferred | Needs hardware verification |
| Fast port gain | `laser1:lock:fast-gain` | Inferred | Needs hardware verification |
| Integrator hold | `laser1:lock:hold` | Inferred | Needs hardware verification |

---

## Gaps and Implementation Choices

1. **FALC 110 paths** — all lock controller paths are inferred from DLC pro
   naming conventions and must be confirmed on hardware with a FALC 110 module
   installed. The SDK `toptica.lasersdk.dlcpro` module does not expose lock
   parameters in its high-level interface; low-level `Client.get/set` is used.

2. **Scan shape strings** — the SDK accepts "TRI", "SIN", "SAW" based on
   observable behavior; manual confirmation against firmware release notes is
   recommended before relying on waveform selection.

3. **Emission commands** — `emission:on` / `emission:off` are exec()-style
   commands rather than a writable boolean; this matches the SDK source behavior
   and front-panel key semantics.

4. **Modulation** — current modulation paths (`dl:cc:mod:...`) are present in
   the parameter tree but not yet surfaced in the high-level API. Mark as
   Planned.

5. **Parameter enumeration** — run `examples/enumerate_parameters.py` (to be
   written) on live hardware to dump the full parameter tree and validate all
   inferred paths.
