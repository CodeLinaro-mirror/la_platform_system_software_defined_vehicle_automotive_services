/*
 * Copyright (C) 2026 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
use crate::message_size::uds_message_size;
use crate::protobuf_deserialize::MessageDeserializeSeed;
use crate::protobuf_serialize::MessageSerialize;
use crate::uds_deserializer::{UdsDeserializer, UdsDeserializerError};
use crate::uds_serializer::{UdsSerializer, UdsSerializerError};
use mockall::automock;
use protobuf::reflect::{MessageDescriptor, MessageRef};
use serde::Serialize;
use serde::de::DeserializeSeed;
use std::sync::Arc;

/// UDS to SDV translator trait.
/// Provides methods to translate protobuf bytes to UDS-compatible bytes to and back,
/// taking protobuf as a description of message format.
#[automock]
pub trait Translator: Send + Sync {
    /// Translates serialized protobuf message `proto_bytes` to UDS message.
    /// Method uses `message_descriptor` to perform reflection-based translation.
    /// Returns serialized UDS message or `TranslatorError`.
    ///
    /// `proto_bytes` are expected to be in format produced by
    /// `MessageDyn::write_to_bytes()`.
    fn translate_from_protobuf_to_uds(
        &self,
        proto_bytes: &[u8],
        message_descriptor: &MessageDescriptor,
    ) -> Result<Vec<u8>, TranslatorError>;

    /// Translates serialized UDS message `proto_bytes` to protobuf message.
    /// Method uses `message_descriptor` to perform reflection-based translation.
    /// Returns serialized protobuf message or `TranslatorError`.
    ///
    /// Returned proto bytes are in format produced by `MessageDyn::write_to_bytes()`.
    fn translate_from_uds_to_protobuf(
        &self,
        uds_bytes: &[u8],
        message_descriptor: &MessageDescriptor,
    ) -> Result<Vec<u8>, TranslatorError>;
}

/// Create new UDS to SDV translator implementation.
pub fn new() -> Arc<dyn Translator> {
    Arc::new(TranslatorImpl)
}

/// UDS to SDV translator implementation.
struct TranslatorImpl;

impl Translator for TranslatorImpl {
    fn translate_from_protobuf_to_uds(
        &self,
        proto_bytes: &[u8],
        message_descriptor: &MessageDescriptor,
    ) -> Result<Vec<u8>, TranslatorError> {
        let message = message_descriptor
            .parse_from_bytes(proto_bytes)
            .map_err(TranslatorError::ProtobufParsing)?;

        // Calculate size of and try to allocate buffer
        let size = uds_message_size(message_descriptor)?;
        let mut buffer = Vec::<u8>::new();
        buffer.try_reserve(size).map_err(|_| TranslatorError::OutOfMemory)?;

        let mut serializer = UdsSerializer::new(&mut buffer);

        MessageSerialize::new(message_descriptor, &MessageRef::new(&*message))
            .serialize(&mut serializer)?;

        // Sanity check
        if buffer.len() != size {
            return Err(TranslatorError::Generic);
        }

        Ok(buffer)
    }

    fn translate_from_uds_to_protobuf(
        &self,
        uds_bytes: &[u8],
        message_descriptor: &MessageDescriptor,
    ) -> Result<Vec<u8>, TranslatorError> {
        let mut deserializer = UdsDeserializer::new(uds_bytes);

        MessageDeserializeSeed::new(message_descriptor)
            .deserialize(&mut deserializer)?
            .write_to_bytes_dyn()
            .map_err(TranslatorError::ProtobufSerialization)
    }
}

/// Error type for translation between protobuf and UDS formats
#[derive(Debug, thiserror::Error)]
pub enum TranslatorError {
    /// Internal error indicating an issue with translator implementation.
    #[error("Internal error indicating an issue with translator implementation")]
    Generic,
    /// Error when parsing message from proto format,
    #[error("Protobuf parsing error: {0}")]
    ProtobufParsing(protobuf::Error),
    /// Error when serializing message to proto format,
    #[error("Protobuf serialization error: {0}")]
    ProtobufSerialization(protobuf::Error),
    /// Error when deserializing message from UDS format,
    #[error("UDS parsing error: {0}")]
    UdsDeserialization(#[from] UdsDeserializerError),
    /// Error when serializing message to UDS format,
    #[error("Protobuf serialization error: {0}")]
    UdsSerialization(#[from] UdsSerializerError),
    /// Not enough memory to allocate a buffer.
    #[error("Error allocating buffer for translation result")]
    OutOfMemory,
    /// Error calculating size of message in diagnostics format.
    #[error("Diagnostics message size can not be calculated")]
    DiagnosticsMessageSizeCalculation,
}

#[cfg(test)]
mod tests {
    use crate::runtime_message_descriptor::{get_message_bytes_from_text, get_message_descriptor};
    use crate::translator::{Translator, TranslatorError, TranslatorImpl};
    use std::vec::Vec;

    #[googletest::test]
    fn translate_from_protobuf_to_uds() {
        let translator = TranslatorImpl {};

        let message_descriptor = get_message_descriptor(
            r#"syntax = 'proto3';

            import "sdv/vsidl/v1/annotations.proto";
            import "sdv/diagnostics/v1/diagnostics.proto";

            message TestProto {
                int64 my_i64 = 1;
                int32 my_i32 = 2;
                uint64 my_u64 = 3;
                uint32 my_u32 = 4;
                double my_f64 = 5;
                float my_f32 = 6;
                bool my_bool = 7;
                InnerProto my_inner_proto = 8;
                int32 my_one_byte_i32 = 9 [(sdv.diagnostics.v1.primitive_byte_size) = ONE];
                uint32 my_two_bytes_u32 = 10 [(sdv.diagnostics.v1.primitive_byte_size) = TWO];
                repeated uint32 my_one_byte_u32_array = 11 [
                    (sdv.diagnostics.v1.primitive_byte_size) = ONE,
                    (sdv.vsidl.v1.repeated_field_max_count) = 2
                ];
                float my_fixed_f32 = 12 [(sdv.diagnostics.v1.fixed_point_encoding) = {
                    scale: 0.001
                    offset: 20
                }];
                double my_fixed_f64 = 13 [(sdv.diagnostics.v1.fixed_point_encoding) = {
                    scale: 0.0001
                    offset: 0
                }];
                OneByteEnum my_one_byte_enum = 14;
                float my_one_byte_fixed_float = 15 [(sdv.diagnostics.v1.fixed_point_encoding) = {
                    scale: 0.001
                    offset: 20
                }, (sdv.diagnostics.v1.primitive_byte_size) = ONE];
                float my_two_byte_fixed_float = 16 [(sdv.diagnostics.v1.fixed_point_encoding) = {
                    scale: 0.001
                    offset: 20
                }, (sdv.diagnostics.v1.primitive_byte_size) = TWO];
                int32 my_skipped_i32 = 17 [(sdv.diagnostics.v1.skip_for_diag) = true];
                int32 my_three_byte_i32 = 18 [(sdv.diagnostics.v1.primitive_byte_size) = THREE];
                uint32 my_three_bytes_u32 = 19 [(sdv.diagnostics.v1.primitive_byte_size) = THREE];
            }

            message InnerProto {
                repeated bool my_fixed_array = 1 [(sdv.vsidl.v1.repeated_field_max_count) = 5];
                string my_fixed_string = 2 [(sdv.vsidl.v1.variable_type_max_size) = 10];
                TestEnum my_enum = 3;
            }

            enum OneByteEnum {
                option (sdv.diagnostics.v1.enum_byte_size) = ONE;

                A = 0;
                B = 1;
                C = 2;
            }

            enum TestEnum {
                A = 0;
                B = 1;
                C = 2;
            }
            "#,
            ".TestProto",
        );

        let proto_bytes = get_message_bytes_from_text(
            &message_descriptor,
            r#"
            my_i64: -64
            my_i32: -32
            my_u64: 64
            my_u32: 32
            my_f64: 6.4
            my_f32: -3.2
            my_bool: true
            my_inner_proto {
              my_fixed_array: true
              my_fixed_array: false
              my_fixed_array: true
              my_fixed_array: false
              my_fixed_array: true
              my_fixed_string: "hello\000\000\000\000\000"
              my_enum: B
            }
            my_one_byte_i32: -120
            my_two_bytes_u32: 1024
            my_one_byte_u32_array: 10
            my_one_byte_u32_array: 20
            my_fixed_f32: 20.101
            my_fixed_f64: -0.010100000000000001
            my_one_byte_enum: B
            my_one_byte_fixed_float: 20.101
            my_two_byte_fixed_float: 20.101
            my_skipped_i32: 1024
            my_three_byte_i32: 32
            my_three_bytes_u32: 32
            "#,
        );

        let mut expected_uds_bytes = Vec::<u8>::new();
        expected_uds_bytes.extend((-64i64).to_be_bytes());
        expected_uds_bytes.extend((-32i32).to_be_bytes());
        expected_uds_bytes.extend(64u64.to_be_bytes());
        expected_uds_bytes.extend(32u32.to_be_bytes());
        expected_uds_bytes.extend(6.4f64.to_be_bytes());
        expected_uds_bytes.extend((-3.2f32).to_be_bytes());
        expected_uds_bytes.push(1);
        expected_uds_bytes.extend(&[1, 0, 1, 0, 1][..]);
        expected_uds_bytes.extend("hello\0\0\0\0\0".as_bytes());
        expected_uds_bytes.extend(1u32.to_be_bytes());
        expected_uds_bytes.push(-120i8 as u8);
        expected_uds_bytes.extend(1024u16.to_be_bytes());
        expected_uds_bytes.push(10);
        expected_uds_bytes.push(20);
        expected_uds_bytes.extend(101i32.to_be_bytes());
        expected_uds_bytes.extend((-101i64).to_be_bytes());
        expected_uds_bytes.push(1i8 as u8);
        expected_uds_bytes.push(101i8 as u8);
        expected_uds_bytes.extend(101i16.to_be_bytes());
        expected_uds_bytes.extend(&[0, 0, 32][..]);
        expected_uds_bytes.extend(&[0, 0, 32][..]);

        let uds_bytes =
            translator.translate_from_protobuf_to_uds(&proto_bytes, &message_descriptor).unwrap();
        assert_eq!(&uds_bytes, &expected_uds_bytes);
    }

    #[test]
    fn translate_from_protobuf_to_uds_with_out_of_memory_error() {
        let translator = TranslatorImpl {};

        let message_descriptor = get_message_descriptor(
            r#"syntax = 'proto3';

            import "sdv/vsidl/v1/annotations.proto";
            import "sdv/diagnostics/v1/diagnostics.proto";

            message TestProto {
                repeated string my_string1 = 1 [(sdv.vsidl.v1.variable_type_max_size) = 2147483647, (sdv.vsidl.v1.repeated_field_max_count) = 2147483647];
            }
            "#,
            ".TestProto",
        );

        let uds_bytes = translator.translate_from_protobuf_to_uds(&[], &message_descriptor);

        match uds_bytes {
            Result::Err(TranslatorError::OutOfMemory) => {}
            _ => panic!("Expected OutOfMemory, actual result: {uds_bytes:#?}"),
        }
    }

    #[googletest::test]
    fn translate_from_uds_to_protobuf() {
        let translator = TranslatorImpl {};

        let message_descriptor = get_message_descriptor(
            r#"syntax = 'proto3';

            import "sdv/vsidl/v1/annotations.proto";
            import "sdv/diagnostics/v1/diagnostics.proto";

            message TestProto {
                int64 my_i64 = 1;
                int32 my_i32 = 2;
                uint64 my_u64 = 3;
                uint32 my_u32 = 4;
                double my_f64 = 5;
                float my_f32 = 6;
                bool my_bool = 7;
                InnerProto my_inner_proto = 8;
                int32 my_one_byte_i32 = 9 [(sdv.diagnostics.v1.primitive_byte_size) = ONE];
                uint32 my_two_bytes_u32 = 10 [(sdv.diagnostics.v1.primitive_byte_size) = TWO];
                repeated uint32 my_one_byte_u32_array = 11 [
                    (sdv.diagnostics.v1.primitive_byte_size) = ONE,
                    (sdv.vsidl.v1.repeated_field_max_count) = 2
                ];
                float my_fixed_f32 = 12 [(sdv.diagnostics.v1.fixed_point_encoding) = {
                    scale: 0.001
                    offset: 20
                }];
                double my_fixed_f64 = 13 [(sdv.diagnostics.v1.fixed_point_encoding) = {
                    scale: 0.0001
                    offset: 0
                }];
                OneByteEnum my_one_byte_enum = 14;
                float my_one_byte_fixed_float = 15 [(sdv.diagnostics.v1.fixed_point_encoding) = {
                    scale: 0.001
                    offset: 20
                }, (sdv.diagnostics.v1.primitive_byte_size) = ONE];
                float my_two_byte_fixed_float = 16 [(sdv.diagnostics.v1.fixed_point_encoding) = {
                    scale: 0.001
                    offset: 20
                }, (sdv.diagnostics.v1.primitive_byte_size) = TWO];
                int32 my_skipped_i32 = 17 [(sdv.diagnostics.v1.skip_for_diag) = true];
                int32 my_three_byte_i32 = 18 [(sdv.diagnostics.v1.primitive_byte_size) = THREE];
                uint32 my_three_bytes_u32 = 19 [(sdv.diagnostics.v1.primitive_byte_size) = THREE];
            }

            message InnerProto {
                repeated bool my_fixed_array = 1 [(sdv.vsidl.v1.repeated_field_max_count) = 5];
                string my_fixed_string = 2 [(sdv.vsidl.v1.variable_type_max_size) = 10];
                TestEnum my_enum = 3;
            }

            enum OneByteEnum {
                option (sdv.diagnostics.v1.enum_byte_size) = ONE;

                A = 0;
                B = 1;
                C = 2;
            }

            enum TestEnum {
                A = 0;
                B = 1;
                C = 2;
            }
            "#,
            ".TestProto",
        );

        let mut uds_bytes = Vec::<u8>::new();
        uds_bytes.extend((-64i64).to_be_bytes());
        uds_bytes.extend((-32i32).to_be_bytes());
        uds_bytes.extend(64u64.to_be_bytes());
        uds_bytes.extend(32u32.to_be_bytes());
        uds_bytes.extend(6.4f64.to_be_bytes());
        uds_bytes.extend((-3.2f32).to_be_bytes());
        uds_bytes.push(1u8);
        uds_bytes.extend(&[1, 0, 1, 0, 1][..]);
        uds_bytes.extend("hello\0\0\0\0\0".as_bytes());
        uds_bytes.extend(1u32.to_be_bytes());
        uds_bytes.push(-120i8 as u8);
        uds_bytes.extend(1024u16.to_be_bytes());
        uds_bytes.push(10u8);
        uds_bytes.push(20u8);
        uds_bytes.extend(101i32.to_be_bytes());
        uds_bytes.extend((-101i64).to_be_bytes());
        uds_bytes.push(1i8 as u8);
        uds_bytes.push(101i8 as u8);
        uds_bytes.extend(101i16.to_be_bytes());
        uds_bytes.extend(&[0, 0, 32][..]);
        uds_bytes.extend(&[0, 0, 32][..]);

        let expected_proto_bytes = get_message_bytes_from_text(
            &message_descriptor,
            r#"
            my_i64: -64
            my_i32: -32
            my_u64: 64
            my_u32: 32
            my_f64: 6.4
            my_f32: -3.2
            my_bool: true
            my_inner_proto {
              my_fixed_array: true
              my_fixed_array: false
              my_fixed_array: true
              my_fixed_array: false
              my_fixed_array: true
              my_fixed_string: "hello\000\000\000\000\000"
              my_enum: B
            }
            my_one_byte_i32: -120
            my_two_bytes_u32: 1024
            my_one_byte_u32_array: 10
            my_one_byte_u32_array: 20
            my_fixed_f32: 20.101
            my_fixed_f64: -0.010100000000000001
            my_one_byte_enum: B
            my_one_byte_fixed_float: 20.101
            my_two_byte_fixed_float: 20.101
            my_three_byte_i32: 32
            my_three_bytes_u32: 32
            "#,
        );

        let proto_bytes =
            translator.translate_from_uds_to_protobuf(&uds_bytes, &message_descriptor).unwrap();
        assert_eq!(&proto_bytes, &expected_proto_bytes);
    }
}
