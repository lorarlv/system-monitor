# Technical Debt & Known Limitations

## 🔴 High Priority

### Reliability

- Unexpected exceptions can stop background metric collection.
- Background task errors are not always reported.
- Outdated metrics can be displayed without a warning.
- Application logging is limited.

### Database

- Database location depends on the working directory.
- Old records are only removed at startup.
- Missing temperature averages can appear as 0°C instead of N/A.

### Monitoring Accuracy

- Readings from different GPUs can potentially be mixed.
- Shared GPU memory can be incorrectly labelled as VRAM.
- Network counter resets can produce negative transfer rates.
- Missing CPU temperatures do not reset the alert counter.

## 🟡 Medium Priority

### Configuration

- Alert thresholds and sampling intervals are hardcoded.
- Some thresholds and monitoring logic are duplicated.
- Database retention is fixed at 24 hours.

### Hardware Monitoring

- Only one GPU is supported at a time.
- CPU temperatures are unavailable on some systems.
- Linux Intel GPU memory monitoring is not implemented.
- Intel GPU usage is estimated using the busiest GPU engine.
- Native Linux hardware monitoring has yet to be physically tested.
- Unavailable metrics do not explain why readings are missing.

### Application Behaviour

- Browser suspension may cause unintended automatic shutdown.
- Multiple application instances can cause port conflicts.
- CLI and API inputs need better validation.
- Network rate calculations rely on the system clock.

### Testing

- No automated React component tests.
- Browser behaviour is primarily tested manually.
- Hardware tests mainly use mocked data.

## 🟢 Low Priority

- No database migration system.
- The CLI network bar has a fixed maximum of 50 Mbps.
- Network unit labels do not match the binary calculations.
- Hardware diagnostics are not exposed through a CLI command.
- Application resource usage has not been formally measured.

---

> Some of these are potential issues rather than reproduced bugs.