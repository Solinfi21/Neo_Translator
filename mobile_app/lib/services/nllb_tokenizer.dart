import 'dart:collection';
import 'dart:convert';
import 'dart:typed_data';

/// Compact binary BPE tokenizer reading `nllb_tok.bin` (`NLT2` format) and
/// producing bit-for-bit identical token IDs to Hugging Face `NllbTokenizerFast`.
class NllbTokenizer {
  NllbTokenizer._({
    required this.vocabStrings,
    required this.pieceToId,
    required this.addedTokens,
    required this.specialIds,
    required this.merges,
    required this.nfkcMap,
    required this.unkId,
    required this.eosId,
  });

  final List<String> vocabStrings;
  final Map<String, int> pieceToId;
  final Map<String, int> addedTokens;
  final Set<int> specialIds;
  final HashMap<int, int> merges; // (idA << 21) | idB -> (rank << 21) | mergedId
  final Map<int, String> nfkcMap;
  final int unkId;
  final int eosId;

  static const int _bitShift = 21;
  static const int _lowMask = (1 << _bitShift) - 1;

  factory NllbTokenizer.fromBytes(Uint8List bytes) {
    final bd = ByteData.sublistView(bytes);
    if (bytes.length < 20 ||
        bytes[0] != 0x4E || // N
        bytes[1] != 0x4C || // L
        bytes[2] != 0x54 || // T
        bytes[3] != 0x32) {
      throw FormatException('Invalid NLT2 tokenizer magic header');
    }

    var offset = 4;
    final vocabCount = bd.getUint32(offset, Endian.little);
    offset += 4;
    final mergeCount = bd.getUint32(offset, Endian.little);
    offset += 4;
    final addedCount = bd.getUint32(offset, Endian.little);
    offset += 4;
    final nfkcCount = bd.getUint32(offset, Endian.little);
    offset += 4;

    final vocabStrings = List<String>.filled(vocabCount, '');
    final pieceToId = HashMap<String, int>();
    for (var i = 0; i < vocabCount; i++) {
      final len = bd.getUint16(offset, Endian.little);
      offset += 2;
      final s = utf8.decode(bytes.sublist(offset, offset + len));
      offset += len;
      vocabStrings[i] = s;
      pieceToId[s] = i;
    }

    final addedTokens = <String, int>{};
    for (var i = 0; i < addedCount; i++) {
      final id = bd.getUint32(offset, Endian.little);
      offset += 4;
      final len = bd.getUint16(offset, Endian.little);
      offset += 2;
      final s = utf8.decode(bytes.sublist(offset, offset + len));
      offset += len;
      addedTokens[s] = id;
    }

    final merges = HashMap<int, int>();
    for (var rank = 0; rank < mergeCount; rank++) {
      final idA = bd.getUint32(offset, Endian.little);
      offset += 4;
      final idB = bd.getUint32(offset, Endian.little);
      offset += 4;
      final merged = bd.getUint32(offset, Endian.little);
      offset += 4;
      merges[(idA << _bitShift) | idB] = (rank << _bitShift) | merged;
    }

    final nfkcMap = HashMap<int, String>();
    for (var i = 0; i < nfkcCount; i++) {
      final cp = bd.getUint32(offset, Endian.little);
      offset += 4;
      final len = bd.getUint16(offset, Endian.little);
      offset += 2;
      nfkcMap[cp] = utf8.decode(bytes.sublist(offset, offset + len));
      offset += len;
    }

    return NllbTokenizer._(
      vocabStrings: vocabStrings,
      pieceToId: pieceToId,
      addedTokens: addedTokens,
      specialIds: {0, 1, 2, 3, ...addedTokens.values},
      merges: merges,
      nfkcMap: nfkcMap,
      unkId: pieceToId['<unk>'] ?? 3,
      eosId: pieceToId['</s>'] ?? 2,
    );
  }

  int langTokenId(String nllbCode) {
    final id = addedTokens[nllbCode];
    if (id == null) {
      throw ArgumentError('Unknown NLLB language code: $nllbCode');
    }
    return id;
  }

  String _normalize(String text) {
    final buf = StringBuffer();
    var lastWasSpace = false;
    var first = true;
    for (final rune in text.runes) {
      final mapped = nfkcMap[rune];
      final chunk = mapped ?? String.fromCharCode(rune);
      for (final ch in chunk.runes) {
        if (ch == 0x20) {
          if (!lastWasSpace) {
            if (!first) buf.write('\u2581');
            lastWasSpace = true;
          }
        } else {
          if (first) {
            buf.write('\u2581');
            first = false;
          }
          buf.writeCharCode(ch);
          lastWasSpace = false;
        }
      }
    }
    return buf.toString();
  }

  List<int> encode(String text, String srcNllbCode) {
    final norm = _normalize(text);
    final ids = <int>[];
    for (final rune in norm.runes) {
      final ch = String.fromCharCode(rune);
      ids.add(pieceToId[ch] ?? unkId);
    }

    while (ids.length >= 2) {
      var bestRank = 1 << 30;
      var bestA = -1;
      var bestB = -1;
      var bestMerged = -1;

      for (var i = 0; i < ids.length - 1; i++) {
        final key = (ids[i] << _bitShift) | ids[i + 1];
        final val = merges[key];
        if (val != null) {
          final rank = val >> _bitShift;
          if (rank < bestRank) {
            bestRank = rank;
            bestA = ids[i];
            bestB = ids[i + 1];
            bestMerged = val & _lowMask;
          }
        }
      }
      if (bestA < 0) break;

      var writeIdx = 0;
      var readIdx = 0;
      while (readIdx < ids.length) {
        if (readIdx + 1 < ids.length &&
            ids[readIdx] == bestA &&
            ids[readIdx + 1] == bestB) {
          ids[writeIdx++] = bestMerged;
          readIdx += 2;
        } else {
          ids[writeIdx++] = ids[readIdx++];
        }
      }
      ids.length = writeIdx;
    }

    return <int>[langTokenId(srcNllbCode), ...ids, eosId];
  }

  String decode(List<int> tokenIds) {
    final buf = StringBuffer();
    for (final id in tokenIds) {
      if (id < 0 || id >= vocabStrings.length || specialIds.contains(id)) {
        continue;
      }
      buf.write(vocabStrings[id]);
    }
    var out = buf.toString().replaceAll('\u2581', ' ');
    if (out.startsWith(' ')) {
      out = out.substring(1);
    }
    return out.trim();
  }
}
