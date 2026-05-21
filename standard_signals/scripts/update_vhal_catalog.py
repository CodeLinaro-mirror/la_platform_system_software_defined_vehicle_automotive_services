#!/usr/bin/env python3
# Copyright (C) 2026 The Android Open Source Project
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Unified VHAL properties standard signals catalog generator and validator."""

import json
import os
import re
import shutil
import sys

def get_paths():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    android_build_top = os.environ.get("ANDROID_BUILD_TOP")
    if not android_build_top:
        android_build_top = os.path.abspath(os.path.join(script_dir, "../../../../.."))

    catalog_dir = os.path.join(android_build_top, "system/software_defined_vehicle/automotive_services/standard_signals/vsidl/catalog/vhal")
    aidl_dir = os.path.join(android_build_top, "hardware/interfaces/automotive/vehicle/aidl_property/android/hardware/automotive/vehicle")
    vehicle_property_aidl = os.path.join(aidl_dir, "VehicleProperty.aidl")

    return android_build_top, catalog_dir, aidl_dir, vehicle_property_aidl


def to_camel_case(snake):
    return "".join(x.title() for x in snake.split("_"))

def parse_vehicle_properties(aidl_path):
    properties = {}
    if not os.path.exists(aidl_path):
        print(f"Error: {aidl_path} not found")
        return properties

    with open(aidl_path, 'r') as f:
        lines = f.readlines()

    in_javadoc = False
    javadoc_lines = []

    idx = 0
    while idx < len(lines):
        line = lines[idx]
        stripped = line.strip()

        if stripped.startswith("/**"):
            in_javadoc = True
            javadoc_lines = []
            stripped_val = stripped[3:].strip()
            if stripped_val:
                javadoc_lines.append(stripped_val)
            idx += 1
            continue

        if in_javadoc:
            if stripped.endswith("*/"):
                in_javadoc = False
                stripped_val = stripped[:-2].strip()
                if stripped_val:
                    if stripped_val.startswith("*"):
                        stripped_val = stripped_val[1:].strip()
                    javadoc_lines.append(stripped_val)
                idx += 1
                continue
            else:
                stripped_val = stripped
                if stripped_val.startswith("*"):
                    stripped_val = stripped_val[1:].strip()
                javadoc_lines.append(stripped_val)
                idx += 1
                continue

        prop_match = re.match(r'^\s*([A-Z0-9_]+)\s*(=|;|,|$)', line)
        if prop_match and not stripped.startswith("const ") and not stripped.startswith("import ") and not stripped.startswith("enum "):
            prop_name = prop_match.group(1)

            def_lines = []
            def_idx = idx
            line_num = idx + 1

            found_terminator = False
            while def_idx < len(lines):
                def_line = lines[def_idx]
                def_lines.append(def_line)
                if ',' in def_line or ';' in def_line:
                    found_terminator = True
                    break
                def_idx += 1

            if not found_terminator:
                def_lines = [line]
                def_idx = idx

            def_block = "".join(def_lines)

            # Extract Group
            group = "SYSTEM"
            group_match = re.search(r'VehiclePropertyGroup[:\.]([A-Z]+)', def_block)
            if group_match:
                group = group_match.group(1)
            elif "VehiclePropertyGroup.VENDOR" in def_block:
                group = "VENDOR"

            # Extract Area
            area = "GLOBAL"
            area_match = re.search(r'VehicleArea[:\.]([A-Z_]+)', def_block)
            if area_match:
                area = area_match.group(1)
            else:
                for possible_area in ["SEAT", "DOOR", "WINDOW", "MIRROR", "WHEEL"]:
                    if f"VehicleArea.{possible_area}" in def_block or f"VehicleArea:{possible_area}" in def_block:
                        area = possible_area
                        break

            # Extract Type
            prop_type = None
            prop_type_match = re.search(r'VehiclePropertyType[:\.](\w+)', def_block)
            if prop_type_match:
                prop_type = prop_type_match.group(1)

            # Parse Javadoc tags
            change_mode = None
            access = None
            unit = None
            req_min_max = False
            req_supported = False
            data_enum = None
            data_enums_count = 0

            clean_comment_lines = []
            for j_line in javadoc_lines:
                # Extract data_enum if present (keep the first match as primary)
                de_match = re.search(r'@data_enum\s+(\w+)', j_line)
                if de_match:
                    data_enums_count += 1
                    if not data_enum:
                        data_enum = de_match.group(1)

                cm_match = re.search(r'@change_mode\s+(?:VehiclePropertyChangeMode\.)?([A-Z_]+)', j_line)
                if cm_match:
                    change_mode = cm_match.group(1)

                acc_match = re.search(r'@access\s+(?:VehiclePropertyAccess\.)?([A-Z_]+)', j_line)
                if acc_match:
                    access = acc_match.group(1)

                u_match = re.search(r'@unit\s+(?:VehicleUnit\.)?([A-Z_0-9]+)', j_line)
                if u_match:
                    unit = u_match.group(1)

                if "@require_min_max_supported_value" in j_line:
                    req_min_max = True
                if "@require_supported_values_list" in j_line:
                    req_supported = True

                if not j_line.strip().startswith("@"):
                    clean_comment_lines.append(j_line.strip())

            if data_enums_count > 1:
                print(f"[WARNING] Property '{prop_name}' has {data_enums_count} @data_enum annotations. Using the first one: '{data_enum}'.")

            doc = " ".join(clean_comment_lines).strip()

            properties[prop_name] = {
                "line_num": line_num,
                "group": group,
                "area": area,
                "change_mode": change_mode,
                "access": access,
                "unit": unit,
                "require_min_max": req_min_max,
                "require_supported": req_supported,
                "doc": doc,
                "data_enum": data_enum,
                "type": prop_type,
                "raw_value": def_block.strip()
            }

            idx = def_idx + 1
            continue

        idx += 1

    return properties

def get_aidl_enum_definitions(aidl_dir):
    enums = {}
    for filename in os.listdir(aidl_dir):
        if not filename.endswith(".aidl") or filename == "VehicleProperty.aidl":
            continue
        filepath = os.path.join(aidl_dir, filename)
        with open(filepath, 'r') as f:
            content = f.read()

        # Find enum declaration
        enum_match = re.search(r'enum\s+(\w+)\s*\{(.*?)\}', content, re.DOTALL)
        if enum_match:
            enum_name = enum_match.group(1)
            enum_body = enum_match.group(2)

            # Strip block comments (/** ... */) and line comments (// ...)
            enum_body_clean = re.sub(r'/\*.*?\*/', '', enum_body, flags=re.DOTALL)
            enum_body_clean = re.sub(r'//.*?\n', '\n', enum_body_clean)

            # Parse individual fields
            fields = []
            entry_pattern = re.compile(r'(\w+)\s*=\s*([0-9xXa-fA-F+\-\|\s\(\)\<\>\~]+),?')
            for m in entry_pattern.finditer(enum_body_clean):
                name = m.group(1)
                val_str = m.group(2).strip()
                try:
                    val = eval(val_str)
                except:
                    val = val_str
                fields.append((name, val))

            enums[enum_name] = {
                "filename": filename,
                "fields": fields
            }
    return enums

def get_group_name(prop_name):
    first_word = prop_name.split("_")[0]

    if first_word == "INFO":
        return "info"
    elif first_word == "PERF":
        return "perf"
    elif first_word == "ENGINE":
        return "engine"
    elif first_word == "EV":
        return "ev"
    elif first_word == "TIRE":
        return "tire"
    elif first_word == "HVAC":
        return "hvac"
    elif first_word in ["CABIN", "SEAT", "DOOR", "WINDOW", "MIRROR", "GLOVE"]:
        return "cabin"
    elif first_word in ["LIGHT", "HEADLIGHTS", "HIGH", "FOG", "HAZARD", "CABIN_LIGHTS", "READING_LIGHTS", "TURN"]:
        return "light"
    elif first_word in ["ADAS", "LANE", "CRUISE", "AUTOMATIC", "FORWARD", "BLIND", "ADAPTIVE", "CROSS", "LOW"]:
        return "adas"
    elif first_word in ["ENV", "SENSORS", "ULTRASONICS"]:
        return "sensors"
    elif first_word == "OBD2":
        return "obd"
    elif first_word == "CLUSTER":
        return "cluster"
    elif first_word == "WATCHDOG":
        return "watchdog"
    else:
        return "vehicle"

def map_type(vhal_type):
    if not vhal_type:
        return "int32"

    t = vhal_type.upper()
    if t == "BOOLEAN":
        return "bool"
    elif t == "INT32":
        return "int32"
    elif t == "INT64":
        return "int64"
    elif t == "FLOAT":
        return "float"
    elif t == "STRING":
        return "string"
    elif t == "BYTES":
        return "bytes"
    elif t == "INT32_VEC":
        return "repeated int32"
    elif t == "INT64_VEC":
        return "repeated int64"
    elif t == "FLOAT_VEC":
        return "repeated float"
    elif t == "MIXED":
        return "MixedValue"
    else:
        raise ValueError(f"Unrecognized VHAL property type: {vhal_type}")

def generate_comment_block(name, prop_info, rel_prop_path):
    lines = []
    lines.append(f"// VHAL Property: {name}")
    lines.append(f"// Group: {prop_info['group']}")
    lines.append(f"// Area: {prop_info['area']}")
    if prop_info['change_mode']:
        lines.append(f"// @change_mode: {prop_info['change_mode']}")
    if prop_info['access']:
        lines.append(f"// @access: {prop_info['access']}")
    if prop_info['unit']:
        lines.append(f"// @unit: {prop_info['unit']}")
    if prop_info['require_min_max']:
        lines.append("// @require_min_max_supported_value")
    if prop_info['require_supported']:
        lines.append("// @require_supported_values_list")

    filename = os.path.basename(rel_prop_path)
    line_num = prop_info['line_num']
    lines.append(f"// Declaration: [{filename}#L{line_num}](https://source.corp.google.com/h/googleplex-android/platform/superproject/main/+/main:{rel_prop_path};l={line_num})")
    return "\n".join(lines)

def build_catalog(android_build_top, catalog_dir, aidl_dir, vehicle_property_aidl):
    print("Step 1: Parsing VehicleProperty.aidl...")
    properties = parse_vehicle_properties(vehicle_property_aidl)
    print(f"Parsed {len(properties)} VHAL properties.")

    print("Step 2: Parsing standalone enum AIDL definitions...")
    enums = get_aidl_enum_definitions(aidl_dir)
    print(f"Loaded {len(enums)} AIDL enum definitions.")

    # Group properties
    groups = {}
    for name, info in properties.items():
        grp = get_group_name(name)
        if grp not in groups:
            groups[grp] = []
        groups[grp].append((name, info))

    if os.path.exists(catalog_dir):
        shutil.rmtree(catalog_dir)
    os.makedirs(catalog_dir, exist_ok=True)

    rel_prop_path = os.path.relpath(vehicle_property_aidl, android_build_top)

    print("Step 3: Writing Proto3 catalog files...")
    for grp, grp_props in groups.items():
        proto_path = os.path.join(catalog_dir, f"{grp}.proto")

        proto_content = []
        proto_content.append("// Copyright (C) 2026 The Android Open Source Project")
        proto_content.append("//")
        proto_content.append("// Licensed under the Apache License, Version 2.0 (the \"License\");")
        proto_content.append("// you may not use this file except in compliance with the License.")
        proto_content.append("// you may obtain a copy of the License at")
        proto_content.append("//")
        proto_content.append("//     http://www.apache.org/licenses/LICENSE-2.0")
        proto_content.append("//")
        proto_content.append("// Unless required by applicable law or agreed to in writing, software")
        proto_content.append("// distributed under the License is distributed on an \"AS IS\" BASIS,")
        proto_content.append("// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.")
        proto_content.append("// See the License for the specific language governing permissions and")
        proto_content.append("// limitations under the License.\n")

        proto_content.append("syntax = \"proto3\";\n")
        proto_content.append("package com.android.sdv.standard_signals.vhal;\n")

        # Include standard dependencies if any are referenced
        has_mixed = any(map_type(info["type"]) == "MixedValue" for _, info in grp_props)
        if grp != "types" and has_mixed:
            proto_content.append("import \"vhal/types.proto\";\n")
        elif grp == "types" or (grp == "vehicle" and not os.path.exists(os.path.join(catalog_dir, "types.proto"))):
            # If writing types.proto, or fallback vehicle.proto requires MixedValue structure
            pass

        # MixedValue struct helper definition in types.proto
        if grp == "types":
            proto_content.append("// Struct representing a complex VHAL property value containing multiple types.")
            proto_content.append("message MixedValue {")
            proto_content.append("  repeated int32 int32_values = 1;")
            proto_content.append("  repeated int64 int64_values = 2;")
            proto_content.append("  repeated float float_values = 3;")
            proto_content.append("  string string_value = 4;")
            proto_content.append("  bytes bytes_value = 5;")
            proto_content.append("}\n")

        for name, info in grp_props:
            msg_name = to_camel_case(name)
            p_type = map_type(info["type"])

            comment_block = generate_comment_block(name, info, rel_prop_path)
            proto_content.append(comment_block)

            proto_content.append(f"message {msg_name} {{")

            data_enum = info["data_enum"]
            if data_enum and data_enum in enums:
                enum_info = enums[data_enum]
                filename = enum_info["filename"]
                enum_path = os.path.join(aidl_dir, filename)
                rel_enum_path = os.path.relpath(enum_path, android_build_top)

                # Add nested enum trace comment
                proto_content.append(f"  // VHAL Enum: {data_enum}")
                proto_content.append(f"  // Declaration: [{filename}](https://source.corp.google.com/h/googleplex-android/platform/superproject/main/+/main:{rel_enum_path})")

                proto_content.append(f"  enum {data_enum} {{")
                fields = enum_info["fields"]

                # Check if the enum has duplicate values (aliases)
                has_duplicates = len(set(val for _, val in fields)) < len(fields)
                if has_duplicates:
                    proto_content.append("    option allow_alias = true;")

                # Zero value compliance check
                has_zero = any(val == 0 for _, val in fields)
                prefix = re.sub(r'(?<!^)(?=[A-Z])', '_', data_enum).upper()
                if not has_zero:
                    proto_content.append(f"    {prefix}_UNSPECIFIED = 0;")

                for name_f, val_f in fields:
                    val_name = name_f if name_f.startswith(prefix) else f"{prefix}_{name_f}"
                    proto_content.append(f"    {val_name} = {val_f};")
                proto_content.append("  }\n")

                if p_type.startswith("repeated"):
                    proto_content.append(f"  repeated {data_enum} value = 1;")
                else:
                    proto_content.append(f"  {data_enum} value = 1;")
            else:
                proto_content.append(f"  {p_type} value = 1;")

            proto_content.append("}\n")

        with open(proto_path, 'w') as f:
            f.write("\n".join(proto_content))
        print(f"Created/Enriched {proto_path}")

    # Generate types.proto if any property uses MixedValue
    any_mixed = False
    for grp, grp_props in groups.items():
        if any(map_type(info["type"]) == "MixedValue" for _, info in grp_props):
            any_mixed = True
            break

    if any_mixed:
        types_path = os.path.join(catalog_dir, "types.proto")
        types_content = []
        types_content.append("// Copyright (C) 2026 The Android Open Source Project")
        types_content.append("//")
        types_content.append("// Licensed under the Apache License, Version 2.0 (the \"License\");")
        types_content.append("// you may not use this file except in compliance with the License.")
        types_content.append("// you may obtain a copy of the License at")
        types_content.append("//")
        types_content.append("//     http://www.apache.org/licenses/LICENSE-2.0")
        types_content.append("//")
        types_content.append("// Unless required by applicable law or agreed to in writing, software")
        types_content.append("// distributed under the License is distributed on an \"AS IS\" BASIS,")
        types_content.append("// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.")
        types_content.append("// See the License for the specific language governing permissions and")
        types_content.append("// limitations under the License.\n")

        types_content.append("syntax = \"proto3\";\n")
        types_content.append("package com.android.sdv.standard_signals.vhal;\n")

        types_content.append("// Struct representing a complex VHAL property value containing multiple types.")
        types_content.append("message MixedValue {")
        types_content.append("  repeated int32 int32_values = 1;")
        types_content.append("  repeated int64 int64_values = 2;")
        types_content.append("  repeated float float_values = 3;")
        types_content.append("  string string_value = 4;")
        types_content.append("  bytes bytes_value = 5;")
        types_content.append("}\n")

        with open(types_path, 'w') as f:
            f.write("\n".join(types_content))
        print(f"Created/Enriched {types_path}")

    # Run clang-format on the generated files to ensure perfect formatting
    clang_format_path = os.path.join(android_build_top, "prebuilts/clang/host/linux-x86/clang-stable/bin/clang-format")
    if os.path.exists(clang_format_path):
        import subprocess
        for filename in os.listdir(catalog_dir):
            if filename.endswith(".proto"):
                proto_path = os.path.join(catalog_dir, filename)
                subprocess.run([clang_format_path, "-i", proto_path])

    return properties

def verify_catalog_links(catalog_dir, properties):
    print("\nStep 4: Running validation and link verification...")

    # Map property name to line_num
    properties_map = {name: info["line_num"] for name, info in properties.items()}
    total_checked = 0
    total_mismatches = 0

    for filename in os.listdir(catalog_dir):
        if not filename.endswith(".proto") or filename == "types.proto":
            continue

        proto_path = os.path.join(catalog_dir, filename)
        with open(proto_path, 'r') as f:
            content = f.read()

        # Split by 'message ' to isolate each property's documentation block
        chunks = content.split("message ")
        for chunk in chunks:
            prop_match = re.search(r'// VHAL Property:\s*([A-Z0-9_]+)', chunk)
            if prop_match:
                prop_name = prop_match.group(1)
                line_match = re.search(r'\[VehicleProperty\.aidl#L(\d+)\]', chunk)
                if line_match:
                    total_checked += 1
                    line_num = int(line_match.group(1))

                    if prop_name not in properties_map:
                        print(f"[ERROR] {filename}: Property {prop_name} not found in VehicleProperty.aidl!")
                        total_mismatches += 1
                        continue

                    expected_line = properties_map[prop_name]
                    if line_num != expected_line:
                        print(f"[ERROR] {filename}: Link for {prop_name} has line {line_num}, but it is actually at line {expected_line}!")
                        total_mismatches += 1
                else:
                    print(f"[WARNING] {filename}: Found property {prop_name} but could not locate its Declaration link.")

    print(f"Verification Complete: Checked {total_checked} links. Found {total_mismatches} mismatches.")
    return total_mismatches == 0

def main():
    android_build_top, catalog_dir, aidl_dir, vehicle_property_aidl = get_paths()
    print(f"Repository Root Resolved: {android_build_top}")

    properties = build_catalog(android_build_top, catalog_dir, aidl_dir, vehicle_property_aidl)

    success = verify_catalog_links(catalog_dir, properties)
    if not success:
        sys.exit(1)
    print("Standard Signals Catalog Build Successful!")

if __name__ == "__main__":
    main()
