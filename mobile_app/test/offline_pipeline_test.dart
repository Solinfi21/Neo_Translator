import 'dart:convert';
import 'dart:ffi';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:offline_translator/services/nllb_tokenizer.dart';
import 'package:offline_translator/services/onnx_metadata_patcher.dart';
import 'package:sherpa_onnx/sherpa_onnx.dart' as sherpa;

void main() {
  test('OnnxMetadataPatcher generates valid tokens.txt and protobuf trailer', () {
    final sampleJson = {
      'audio': {'sample_rate': 22050},
      'espeak': {'voice': 'hi'},
      'num_speakers': 1,
      'phoneme_id_map': {
        '_': [0],
        ' ': [3],
        'a': [14],
        '\n': [99],
        'aɪ': [200],
      },
    };
    final tokens = OnnxMetadataPatcher.generateTokensTxt(sampleJson);
    expect(tokens, contains('_ 0'));
    expect(tokens, contains('a 14'));
    expect(tokens.contains('\n99'), isFalse);
    expect(tokens.contains('aɪ'), isFalse);

    final trailer = OnnxMetadataPatcher.buildPiperMetadataTrailer(
      sampleJson,
      'Hindi',
    );
    expect(utf8.decode(trailer, allowMalformed: true), contains('piper'));
    expect(utf8.decode(trailer, allowMalformed: true), contains('Hindi'));
  });

  test('NllbTokenizer NLT2 binary parity and Silero VAD bundle check', () async {
    final assetsRoot = Directory('assets').existsSync()
        ? 'assets'
        : r'f:\kaam\Project\Neo_Translator\mobile_app\assets';
    expect(Directory(assetsRoot).existsSync(), isTrue);

    final tokBytes =
        File('$assetsRoot\\models\\nllb\\nllb_tok.bin').readAsBytesSync();
    final tok = NllbTokenizer.fromBytes(tokBytes);

    final tokCases = [
      ('Hello, can you please help me?', 'eng_Latn', 10, 256047),
      ('Thank you very much!', 'eng_Latn', 7, 256047),
      ('नमस्ते, क्या आप मेरी मदद कर सकते हैं?', 'hin_Deva', 13, 256068),
      ('रेलवे स्टेशन यहाँ से कितनी दूर है?', 'hin_Deva', 10, 256068),
      ('नमस्कार, तुम्ही मला मदत करू शकता का?', 'mar_Deva', 12, 256116),
      ('નમસ્તે, તમે મને મદદ કરી શકો છો?', 'guj_Gujr', 13, 256064),
      ('ನಮಸ್ಕಾರ, ನೀವು ನನಗೆ ಸಹಾಯ ಮಾಡಬಹುದೇ?', 'kan_Knda', 12, 256083),
      ('¡Hola! ¿Puede ayudarme, por favor?', 'spa_Latn', 15, 256161),
    ];
    for (final c in tokCases) {
      final ids = tok.encode(c.$1, c.$2);
      expect(ids.first, equals(c.$4));
      expect(ids.last, equals(2));
      expect(ids.length, equals(c.$3));
      expect(tok.decode(ids), equals(c.$1));
    }

    if (Platform.isWindows) {
      final localAppData = Platform.environment['LOCALAPPDATA'] ?? '';
      final winDir =
          '$localAppData\\Pub\\Cache\\hosted\\pub.dev\\sherpa_onnx_windows-2.0.4\\windows\\x64';
      DynamicLibrary.open('$winDir\\onnxruntime.dll');
      DynamicLibrary.open('$winDir\\sherpa-onnx-c-api.dll');
    }
    await sherpa.initBindingsAsync();

    final vad = sherpa.VoiceActivityDetector(
      config: sherpa.VadModelConfig(
        sileroVad: sherpa.SileroVadModelConfig(
          model: '$assetsRoot\\models\\vad\\silero_vad.onnx',
          threshold: 0.45,
          minSilenceDuration: 0.45,
          minSpeechDuration: 0.25,
          maxSpeechDuration: 15.0,
        ),
        sampleRate: 16000,
        numThreads: 1,
      ),
      bufferSizeInSeconds: 20.0,
    );
    expect(vad.isEmpty(), isTrue);
    vad.free();
  });
}
