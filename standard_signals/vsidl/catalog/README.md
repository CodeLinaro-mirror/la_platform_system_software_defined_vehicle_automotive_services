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

# Standard Signals Catalog

> [!WARNING]
> **Experimental APIs**: The signals defined in this catalog are currently in a prototype phase and are considered experimental. These APIs are subject to change or removal without notice.

VSIDL catalog of Standard Software Defined Vehicle (SDV) Signals.

This directory contains the idiomatic Protobuf messages representing Android Vehicle Hardware Abstraction Layer (VHAL) properties, establishing a standardized, type-safe signals catalog for SDV service components.

---

## Current State of the Catalog

The standard signals catalog comprises **14 category-specific Protobuf files** (along with a shared `types.proto` helper file) containing a total of **280 mapped VHAL property signals**.

---

## How the Catalog Was Created

The catalog was established to migrate existing vehicle software architectures toward Software Defined Vehicle standard signals.

### 1. Reference Mapping Sources
The authoritative source-of-truth for VHAL properties is **`VehicleProperty.aidl`** in the Android Automotive package. The properties defined there were analyzed and parsed according to logical system domain areas.

### 2. Mapping Rules Applied
*   **Domain-Specific Grouping**: Properties are grouped by prefix into corresponding `.proto` files (e.g. `INFO_` -> `info.proto`, comfort/cabin comforts -> `cabin.proto`, performance telemetry -> `perf.proto`).
*   **CamelCase Naming Scheme**: Constants from VHAL are mapped to corresponding CamelCase message names (e.g., `PERF_ODOMETER` -> `message PerfOdometer`).
*   **Type Coercion**: System telemetry types are coerced to standard Protobuf counterparts: `BOOLEAN` -> `bool`, `INT32/64` -> `int32/64`, `FLOAT` -> `float`, `MIXED` -> custom `MixedValue` helper struct.
*   **Tracing Metadata**: Direct reference links to source declarations on Google Internal Code Search are attached as code comments to all messages and nested enums, helping ensure full traceability.

---

## Future Maintenance & Skill Reuse

If the VHAL property definitions are updated or custom VHAL properties are added, the catalog must be expanded following the strict rules defined in the **`vhal-to-sdv`** skill.

The conversion skill is codified under:
*   **Global Google3 Path**: `//depot/google3/experimental/sdv-automotive-services/skills/vhal_to_sdv/SKILL.md`

> [!TIP]
> When adding or modifying a signal definition, refer to this skill to ensure alignment with nested enum zero-value compliance, trace comment schemas, naming conventions, and mixed-value structure specifications.

