class VoiceModelSpec {
  const VoiceModelSpec({
    required this.modelName,
    required this.repoPath,
    required this.approxBytes,
    required this.gender,
  });

  final String modelName;
  final String repoPath;
  final int approxBytes;
  final String gender; // 'female', 'male', or 'both'
}

class LanguageMeta {
  const LanguageMeta({
    required this.code,
    required this.name,
    required this.nativeName,
    required this.hindiName,
    required this.nllbCode,
    required this.whisperCode,
    required this.espeakVoice,
    required this.sizeMb,
    required this.hasAsr,
    this.voices = const [],
    this.numSpeakers = 1,
    this.maleSpeakerId = 0,
    this.femaleSpeakerId = 0,
  });

  final String code;
  final String name;
  final String nativeName;
  final String hindiName;
  final String nllbCode;
  final String? whisperCode;
  final String? espeakVoice;
  final int sizeMb;
  final bool hasAsr;
  final List<VoiceModelSpec> voices;
  final int numSpeakers;
  final int maleSpeakerId;
  final int femaleSpeakerId;

  bool get hasTts => voices.isNotEmpty;

  String modelForProfile(String profileId) {
    if (voices.isEmpty) return '';
    final isMale = profileId.startsWith('male');
    final targetGender = isMale ? 'male' : 'female';
    for (final v in voices) {
      if (v.gender == targetGender || v.gender == 'both') {
        return v.modelName;
      }
    }
    return voices.first.modelName;
  }

  int speakerIdForProfile(String profileId) {
    if (numSpeakers <= 1) return 0;
    final isMale = profileId.startsWith('male');
    return isMale ? maleSpeakerId % numSpeakers : femaleSpeakerId % numSpeakers;
  }
}

class VoiceProfile {
  const VoiceProfile({
    required this.id,
    required this.gender,
    required this.label,
    required this.speedFactor,
  });

  final String id;
  final String gender;
  final String label;
  final double speedFactor;
}

class TourismPhrase {
  const TourismPhrase({
    required this.id,
    required this.category,
    required this.translations,
  });

  final String id;
  final String category;
  final Map<String, String> translations;
}

const String piperVoicesBaseUrl =
    'https://huggingface.co/rhasspy/piper-voices/resolve/main/';

const List<double> speedOptions = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0];

const Map<String, VoiceProfile> voiceProfiles = {
  'female_1': VoiceProfile(
    id: 'female_1',
    gender: 'female',
    label: 'Female (महिला आवाज़)',
    speedFactor: 1.0,
  ),
  'male_1': VoiceProfile(
    id: 'male_1',
    gender: 'male',
    label: 'Male (पुरुष आवाज़)',
    speedFactor: 1.0,
  ),
};

const Map<String, LanguageMeta> languageCatalog = {
  'hi': LanguageMeta(
    code: 'hi',
    name: 'Hindi',
    nativeName: 'हिन्दी',
    hindiName: 'हिन्दी',
    nllbCode: 'hin_Deva',
    whisperCode: 'hi',
    espeakVoice: 'hi',
    sizeMb: 121,
    hasAsr: true,
    voices: [
      VoiceModelSpec(
        modelName: 'hi_IN-priyamvada-medium',
        repoPath: 'hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium.onnx',
        approxBytes: 63516050,
        gender: 'female',
      ),
      VoiceModelSpec(
        modelName: 'hi_IN-pratham-medium',
        repoPath: 'hi/hi_IN/pratham/medium/hi_IN-pratham-medium.onnx',
        approxBytes: 63516050,
        gender: 'male',
      ),
    ],
  ),
  'en': LanguageMeta(
    code: 'en',
    name: 'English',
    nativeName: 'English',
    hindiName: 'अंग्रेज़ी',
    nllbCode: 'eng_Latn',
    whisperCode: 'en',
    espeakVoice: 'en-us',
    sizeMb: 121,
    hasAsr: true,
    voices: [
      VoiceModelSpec(
        modelName: 'en_US-lessac-medium',
        repoPath: 'en/en_US/lessac/medium/en_US-lessac-medium.onnx',
        approxBytes: 63201294,
        gender: 'female',
      ),
      VoiceModelSpec(
        modelName: 'en_US-ryan-medium',
        repoPath: 'en/en_US/ryan/medium/en_US-ryan-medium.onnx',
        approxBytes: 63104526,
        gender: 'male',
      ),
    ],
  ),
  'mr': LanguageMeta(
    code: 'mr',
    name: 'Marathi',
    nativeName: 'मराठी',
    hindiName: 'मराठी',
    nllbCode: 'mar_Deva',
    whisperCode: 'mr',
    espeakVoice: 'mr',
    sizeMb: 73,
    hasAsr: true,
    numSpeakers: 9,
    femaleSpeakerId: 0,
    maleSpeakerId: 4,
    voices: [
      VoiceModelSpec(
        modelName: 'mr_IN-google-medium',
        repoPath: 'mr/mr_IN/google/medium/mr_IN-google-medium.onnx',
        approxBytes: 76768000,
        gender: 'both',
      ),
    ],
  ),
  'gu': LanguageMeta(
    code: 'gu',
    name: 'Gujarati',
    nativeName: 'ગુજરાતી',
    hindiName: 'गुजराती',
    nllbCode: 'guj_Gujr',
    whisperCode: 'gu',
    espeakVoice: 'gu',
    sizeMb: 73,
    hasAsr: true,
    numSpeakers: 35,
    femaleSpeakerId: 0,
    maleSpeakerId: 12,
    voices: [
      VoiceModelSpec(
        modelName: 'gu_IN-google-medium',
        repoPath: 'gu/gu_IN/google/medium/gu_IN-google-medium.onnx',
        approxBytes: 76820000,
        gender: 'both',
      ),
    ],
  ),
  'kn': LanguageMeta(
    code: 'kn',
    name: 'Kannada',
    nativeName: 'ಕನ್ನಡ',
    hindiName: 'कन्नड़',
    nllbCode: 'kan_Knda',
    whisperCode: 'kn',
    espeakVoice: 'kn',
    sizeMb: 73,
    hasAsr: true,
    numSpeakers: 45,
    femaleSpeakerId: 0,
    maleSpeakerId: 15,
    voices: [
      VoiceModelSpec(
        modelName: 'kn_IN-google-medium',
        repoPath: 'kn/kn_IN/google/medium/kn_IN-google-medium.onnx',
        approxBytes: 76840000,
        gender: 'both',
      ),
    ],
  ),
  'te': LanguageMeta(
    code: 'te',
    name: 'Telugu',
    nativeName: 'తెలుగు',
    hindiName: 'तेलुगु',
    nllbCode: 'tel_Telu',
    whisperCode: 'te',
    espeakVoice: 'te',
    sizeMb: 60,
    hasAsr: true,
    voices: [
      VoiceModelSpec(
        modelName: 'te_IN-maya-medium',
        repoPath: 'te/te_IN/maya/medium/te_IN-maya-medium.onnx',
        approxBytes: 63200000,
        gender: 'both',
      ),
    ],
  ),
  'ml': LanguageMeta(
    code: 'ml',
    name: 'Malayalam',
    nativeName: 'മലയാളം',
    hindiName: 'मलयालम',
    nllbCode: 'mal_Mlym',
    whisperCode: 'ml',
    espeakVoice: 'ml',
    sizeMb: 60,
    hasAsr: true,
    voices: [
      VoiceModelSpec(
        modelName: 'ml_IN-arjun-medium',
        repoPath: 'ml/ml_IN/arjun/medium/ml_IN-arjun-medium.onnx',
        approxBytes: 63200000,
        gender: 'both',
      ),
    ],
  ),
  'es': LanguageMeta(
    code: 'es',
    name: 'Spanish',
    nativeName: 'Español',
    hindiName: 'स्पेनिश',
    nllbCode: 'spa_Latn',
    whisperCode: 'es',
    espeakVoice: 'es',
    sizeMb: 60,
    hasAsr: true,
    voices: [
      VoiceModelSpec(
        modelName: 'es_ES-davefx-medium',
        repoPath: 'es/es_ES/davefx/medium/es_ES-davefx-medium.onnx',
        approxBytes: 63200000,
        gender: 'both',
      ),
    ],
  ),
  'bn': LanguageMeta(
    code: 'bn',
    name: 'Bengali',
    nativeName: 'বাংলা',
    hindiName: 'बंगाली',
    nllbCode: 'ben_Beng',
    whisperCode: 'bn',
    espeakVoice: null,
    sizeMb: 0,
    hasAsr: true,
  ),
  'ta': LanguageMeta(
    code: 'ta',
    name: 'Tamil',
    nativeName: 'தமிழ்',
    hindiName: 'तमिल',
    nllbCode: 'tam_Taml',
    whisperCode: 'ta',
    espeakVoice: null,
    sizeMb: 0,
    hasAsr: true,
  ),
  'ur': LanguageMeta(
    code: 'ur',
    name: 'Urdu',
    nativeName: 'اردو',
    hindiName: 'उर्दू',
    nllbCode: 'urd_Arab',
    whisperCode: 'ur',
    espeakVoice: null,
    sizeMb: 0,
    hasAsr: true,
  ),
  'pa': LanguageMeta(
    code: 'pa',
    name: 'Punjabi',
    nativeName: 'ਪੰਜਾਬੀ',
    hindiName: 'पंजाबी',
    nllbCode: 'pan_Guru',
    whisperCode: 'pa',
    espeakVoice: null,
    sizeMb: 0,
    hasAsr: true,
  ),
  'as': LanguageMeta(
    code: 'as',
    name: 'Assamese',
    nativeName: 'অসমীয়া',
    hindiName: 'असमिया',
    nllbCode: 'asm_Beng',
    whisperCode: 'as',
    espeakVoice: null,
    sizeMb: 0,
    hasAsr: true,
  ),
  'or': LanguageMeta(
    code: 'or',
    name: 'Odia',
    nativeName: 'ଓଡ଼ିଆ',
    hindiName: 'ओडिया',
    nllbCode: 'ory_Orya',
    whisperCode: null,
    espeakVoice: null,
    sizeMb: 0,
    hasAsr: false,
  ),
};
