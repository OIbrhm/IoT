// Copy this file to secrets.h (git-ignored) and replace the zeros with random bytes.
// Both bands must be built with the same secrets.h. To make random bytes:
//   python -c "import secrets; print(', '.join(hex(b) for b in secrets.token_bytes(16)))"
#pragma once
#define ESPNOW_PMK { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 }   // primary master key: protects the LMK
#define ESPNOW_LMK { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 }   // local master key: encrypts the frames
