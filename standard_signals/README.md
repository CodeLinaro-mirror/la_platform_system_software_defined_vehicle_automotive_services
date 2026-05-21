<!--
  Copyright (C) 2026 The Android Open Source Project

  Licensed under the Apache License, Version 2.0 (the "License");
  you may not use this file except in compliance with the License.
  You may obtain a copy of the License at

      http://www.apache.org/licenses/LICENSE-2.0

  Unless required by applicable law or agreed to in writing, software
  distributed under the License is distributed on an "AS IS" BASIS,
  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
  See the License for the specific language governing permissions and
  limitations under the License.
-->

# Standard Signals

A catalog of standard signals for use in automotive applications and related utilities.

## Automation & Generation Scripts

The `scripts/` directory contains the utility toolchain used to compile, group, enrich, and validate the VHAL properties catalog from the AIDL source of truth.

*   **`update_vhal_catalog.py`**: A single, unified builder and validation script that:
    1. **Parses** `VehicleProperty.aidl` to extract property names, types, docstrings, values, and VHAL annotations (group, area, access, unit, change mode).
    2. **Parses** standalone enum `.aidl` definitions to resolve allowed nested enum structures.
    3. **Groups & Maps** VHAL fields to category-specific Protobuf files with Proto3 type safety and zero-value enum compliance.
    4. **Enriches & Links** each message and enum option with metadata comments and deeply-anchored, traceable Google Internal Code Search hyperlinks.
    5. **Validates** all generated hyperlinks against the local VHAL AIDL properties source.

To regenerate and validate the entire catalog as a single command, run:
```bash
./system/software_defined_vehicle/automotive_services/standard_signals/scripts/update_vhal_catalog.py
```

## Directory Structure

*   **`scripts/`**: Build, consolidation, and verification scripts for generating catalog files.
*   **`vsidl/catalog/`**: Domain-specific Proto3 definitions representing the compiled VHAL properties.
*   **`vsidl/generated_rs/`**: Auto-generated Rust libraries mapped from the VSIDL schemas.


