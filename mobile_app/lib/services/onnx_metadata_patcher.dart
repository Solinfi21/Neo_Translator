import 'dart:convert';
import 'dart:typed_data';

/// Appends `metadata_props` (Protobuf field 14 on ONNX ModelProto) so raw
/// rhasspy/piper-voices `.onnx` files load cleanly in `sherpa_onnx`.
class OnnxMetadataPatcher {
  static Uint8List _encodeVarint(int value) {
    final out = <int>[];
    var v = value;
    while (true) {
      final b = v & 0x7F;
      v = v >> 7;
      if (v != 0) {
        out.add(b | 0x80);
      } else {
        out.add(b);
        return Uint8List.fromList(out);
      }
    }
  }

  static Uint8List _encodeLengthDelimited(int fieldNum, List<int> payload) {
    final tag = _encodeVarint((fieldNum << 3) | 2);
    final len = _encodeVarint(payload.length);
    final out = BytesBuilder(copy: false)
      ..add(tag)
      ..add(len)
      ..add(payload);
    return out.toBytes();
  }

  static Uint8List buildPiperMetadataTrailer(
    Map<String, dynamic> piperJson,
    String languageName,
  ) {
    final audio = (piperJson['audio'] as Map<String, dynamic>?) ?? const {};
    var sampleRate = (audio['sample_rate'] as num?)?.toInt() ?? 22050;
    if (sampleRate == 22500) sampleRate = 22050;

    final espeak = (piperJson['espeak'] as Map<String, dynamic>?) ?? const {};
    var voice = (piperJson['lang_code'] as String?) ??
        (espeak['voice'] as String?) ??
        'en-us';
    if (voice == 'pt-PT') voice = 'pt';

    final numSpeakers = (piperJson['num_speakers'] as num?)?.toInt() ?? 1;

    final meta = <String, String>{
      'model_type': 'vits',
      'comment': 'piper',
      'language': languageName,
      'voice': voice,
      'version': '1',
      'has_espeak': '1',
      'has_g2pw': '0',
      'n_speakers': '$numSpeakers',
      'sample_rate': '$sampleRate',
    };

    final extra = BytesBuilder(copy: false);
    for (final entry in meta.entries) {
      final kb = utf8.encode(entry.key);
      final vb = utf8.encode(entry.value);
      final kvBytes = BytesBuilder(copy: false)
        ..add(_encodeLengthDelimited(1, kb))
        ..add(_encodeLengthDelimited(2, vb));
      extra.add(_encodeLengthDelimited(14, kvBytes.toBytes()));
    }
    return extra.toBytes();
  }

  static Uint8List appendPiperMetadata(
    Uint8List rawOnnx,
    Map<String, dynamic> piperJson,
    String languageName,
  ) {
    final trailer = buildPiperMetadataTrailer(piperJson, languageName);
    final combined = BytesBuilder(copy: false)
      ..add(rawOnnx)
      ..add(trailer);
    return combined.toBytes();
  }

  static String generateTokensTxt(Map<String, dynamic> piperJson) {
    final idMap =
        (piperJson['phoneme_id_map'] as Map<String, dynamic>?) ?? const {};
    final buf = StringBuffer();
    for (final entry in idMap.entries) {
      final s = entry.key;
      if (s == '\n' || s.length > 1) continue;
      final val = entry.value;
      final id = val is List && val.isNotEmpty ? (val.first as num).toInt() : (val as num).toInt();
      buf.writeln('$s $id');
    }
    return buf.toString();
  }
}
