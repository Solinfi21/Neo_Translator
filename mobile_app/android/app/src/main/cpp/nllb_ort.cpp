#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <memory>
#include <string>
#include <vector>

#include "onnxruntime_c_api.h"

namespace {

constexpr int kNumLayers = 12;
constexpr int kPastCount = kNumLayers * 4;

struct NllbEngine {
    void* ort_dl = nullptr;
    const OrtApi* api = nullptr;
    OrtEnv* env = nullptr;
    OrtSessionOptions* opts = nullptr;
    OrtMemoryInfo* mem = nullptr;
    OrtSession* enc = nullptr;
    OrtSession* dec = nullptr;

    std::vector<std::string> dec_in_names;
    std::vector<const char*> dec_in_cstrs;
    std::vector<std::string> dec_out_names;
    std::vector<const char*> dec_out_cstrs;

    int idx_input_ids = -1;
    int idx_enc_hs = -1;
    int idx_enc_mask = -1;
    int idx_use_cache = -1;
    int idx_past[kPastCount];
    int idx_next_token = -1;
    int idx_present[kPastCount];

    NllbEngine() {
        for (int i = 0; i < kPastCount; ++i) {
            idx_past[i] = -1;
            idx_present[i] = -1;
        }
    }

    ~NllbEngine() {
        if (api) {
            if (dec) api->ReleaseSession(dec);
            if (enc) api->ReleaseSession(enc);
            if (mem) api->ReleaseMemoryInfo(mem);
            if (opts) api->ReleaseSessionOptions(opts);
            if (env) api->ReleaseEnv(env);
        }
    }
};

void write_err(char* buf, int32_t len, const char* msg) {
    if (!buf || len <= 0) return;
    std::snprintf(buf, static_cast<size_t>(len), "%s", msg ? msg : "Unknown error");
}

bool check_status(const OrtApi* api, OrtStatus* st, char* err_buf, int32_t err_len) {
    if (!st) return true;
    const char* msg = api->GetErrorMessage(st);
    write_err(err_buf, err_len, msg);
    api->ReleaseStatus(st);
    return false;
}

int parse_kv_slot(const std::string& name, const std::string& prefix) {
    if (name.rfind(prefix, 0) != 0) return -1;
    const char* p = name.c_str() + prefix.size();
    char* endp = nullptr;
    long layer = std::strtol(p, &endp, 10);
    if (endp == p || layer < 0 || layer >= kNumLayers) return -1;
    std::string rest(endp);
    if (rest == ".decoder.key") return static_cast<int>(layer) * 4 + 0;
    if (rest == ".decoder.value") return static_cast<int>(layer) * 4 + 1;
    if (rest == ".encoder.key") return static_cast<int>(layer) * 4 + 2;
    if (rest == ".encoder.value") return static_cast<int>(layer) * 4 + 3;
    return -1;
}

}  // namespace

extern "C" {

__attribute__((visibility("default")))
void* nllb_create(const char* model_dir, int32_t num_threads, char* err_buf, int32_t err_len) {
    if (!model_dir) {
        write_err(err_buf, err_len, "model_dir is null");
        return nullptr;
    }

    auto eng = std::make_unique<NllbEngine>();
    eng->ort_dl = dlopen("libonnxruntime.so", RTLD_NOW | RTLD_LOCAL);
    if (!eng->ort_dl) {
        write_err(err_buf, err_len, dlerror());
        return nullptr;
    }

    using GetApiBaseFn = const OrtApiBase* (*)(void);
    auto get_api_base = reinterpret_cast<GetApiBaseFn>(dlsym(eng->ort_dl, "OrtGetApiBase"));
    if (!get_api_base) {
        write_err(err_buf, err_len, "OrtGetApiBase symbol missing in libonnxruntime.so");
        return nullptr;
    }

    const OrtApiBase* base = get_api_base();
    if (!base) {
        write_err(err_buf, err_len, "OrtGetApiBase returned null");
        return nullptr;
    }

    const uint32_t try_versions[] = {28, 24, 21, 20, 17};
    for (uint32_t v : try_versions) {
        eng->api = base->GetApi(v);
        if (eng->api) break;
    }
    if (!eng->api) {
        write_err(err_buf, err_len, "No compatible ORT API version found");
        return nullptr;
    }

    const OrtApi* api = eng->api;
    if (!check_status(api, api->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "nllb_ort", &eng->env), err_buf, err_len)) {
        return nullptr;
    }
    if (!check_status(api, api->CreateSessionOptions(&eng->opts), err_buf, err_len)) {
        return nullptr;
    }
    int threads = (num_threads > 0 && num_threads <= 8) ? num_threads : 4;
    if (!check_status(api, api->SetIntraOpNumThreads(eng->opts, threads), err_buf, err_len)) {
        return nullptr;
    }
    if (!check_status(api, api->SetSessionGraphOptimizationLevel(eng->opts, ORT_ENABLE_EXTENDED), err_buf, err_len)) {
        return nullptr;
    }
    if (!check_status(api, api->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &eng->mem), err_buf, err_len)) {
        return nullptr;
    }

    std::string dir(model_dir);
    std::string enc_path = dir + "/encoder.onnx";
    std::string dec_path = dir + "/decoder.onnx";

    if (!check_status(api, api->CreateSession(eng->env, enc_path.c_str(), eng->opts, &eng->enc), err_buf, err_len)) {
        return nullptr;
    }
    if (!check_status(api, api->CreateSession(eng->env, dec_path.c_str(), eng->opts, &eng->dec), err_buf, err_len)) {
        return nullptr;
    }

    OrtAllocator* alloc = nullptr;
    if (!check_status(api, api->GetAllocatorWithDefaultOptions(&alloc), err_buf, err_len)) {
        return nullptr;
    }

    size_t in_cnt = 0;
    size_t out_cnt = 0;
    if (!check_status(api, api->SessionGetInputCount(eng->dec, &in_cnt), err_buf, err_len)) return nullptr;
    if (!check_status(api, api->SessionGetOutputCount(eng->dec, &out_cnt), err_buf, err_len)) return nullptr;

    eng->dec_in_names.resize(in_cnt);
    for (size_t i = 0; i < in_cnt; ++i) {
        char* name = nullptr;
        if (!check_status(api, api->SessionGetInputName(eng->dec, i, alloc, &name), err_buf, err_len)) return nullptr;
        eng->dec_in_names[i] = name;
        (void)api->AllocatorFree(alloc, name);
        const std::string& nm = eng->dec_in_names[i];
        if (nm == "input_ids") eng->idx_input_ids = static_cast<int>(i);
        else if (nm == "encoder_hidden_states") eng->idx_enc_hs = static_cast<int>(i);
        else if (nm == "encoder_attention_mask") eng->idx_enc_mask = static_cast<int>(i);
        else if (nm == "use_cache_branch") eng->idx_use_cache = static_cast<int>(i);
        else {
            int slot = parse_kv_slot(nm, "past_key_values.");
            if (slot >= 0) eng->idx_past[slot] = static_cast<int>(i);
        }
    }
    eng->dec_in_cstrs.resize(in_cnt);
    for (size_t i = 0; i < in_cnt; ++i) eng->dec_in_cstrs[i] = eng->dec_in_names[i].c_str();

    eng->dec_out_names.resize(out_cnt);
    for (size_t i = 0; i < out_cnt; ++i) {
        char* name = nullptr;
        if (!check_status(api, api->SessionGetOutputName(eng->dec, i, alloc, &name), err_buf, err_len)) return nullptr;
        eng->dec_out_names[i] = name;
        (void)api->AllocatorFree(alloc, name);
        const std::string& nm = eng->dec_out_names[i];
        if (nm == "next_token") eng->idx_next_token = static_cast<int>(i);
        else {
            int slot = parse_kv_slot(nm, "present.");
            if (slot >= 0) eng->idx_present[slot] = static_cast<int>(i);
        }
    }
    eng->dec_out_cstrs.resize(out_cnt);
    for (size_t i = 0; i < out_cnt; ++i) eng->dec_out_cstrs[i] = eng->dec_out_names[i].c_str();

    if (eng->idx_input_ids < 0 || eng->idx_enc_hs < 0 || eng->idx_enc_mask < 0 ||
        eng->idx_use_cache < 0 || eng->idx_next_token < 0) {
        write_err(err_buf, err_len, "Unexpected decoder tensor signature");
        return nullptr;
    }
    for (int i = 0; i < kPastCount; ++i) {
        if (eng->idx_past[i] < 0 || eng->idx_present[i] < 0) {
            write_err(err_buf, err_len, "Missing KV-cache tensor slot in decoder");
            return nullptr;
        }
    }

    return eng.release();
}

__attribute__((visibility("default")))
int32_t nllb_translate(
    void* handle,
    const int64_t* input_ids,
    int32_t input_len,
    int64_t tgt_lang_id,
    int32_t max_len,
    int64_t* out_ids,
    int32_t* out_len,
    char* err_buf,
    int32_t err_len
) {
    if (!handle || !input_ids || input_len <= 0 || !out_ids || !out_len || max_len <= 0) {
        write_err(err_buf, err_len, "Invalid translate arguments");
        return -1;
    }
    *out_len = 0;

    auto* eng = static_cast<NllbEngine*>(handle);
    const OrtApi* api = eng->api;

    std::vector<int64_t> enc_ids(input_ids, input_ids + input_len);
    std::vector<int64_t> enc_mask(static_cast<size_t>(input_len), 1);
    const int64_t enc_shape[2] = {1, input_len};

    OrtValue* enc_ids_val = nullptr;
    OrtValue* enc_mask_val = nullptr;
    OrtValue* enc_hs_val = nullptr;
    OrtValue* empty_kv = nullptr;
    std::vector<OrtValue*> owned_kv(kPastCount, nullptr);

    auto cleanup = [&]() {
        for (OrtValue*& v : owned_kv) {
            if (v) { api->ReleaseValue(v); v = nullptr; }
        }
        if (empty_kv) { api->ReleaseValue(empty_kv); empty_kv = nullptr; }
        if (enc_hs_val) { api->ReleaseValue(enc_hs_val); enc_hs_val = nullptr; }
        if (enc_mask_val) { api->ReleaseValue(enc_mask_val); enc_mask_val = nullptr; }
        if (enc_ids_val) { api->ReleaseValue(enc_ids_val); enc_ids_val = nullptr; }
    };

    if (!check_status(api, api->CreateTensorWithDataAsOrtValue(
            eng->mem, enc_ids.data(), enc_ids.size() * sizeof(int64_t),
            enc_shape, 2, ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, &enc_ids_val), err_buf, err_len)) {
        cleanup();
        return -2;
    }
    if (!check_status(api, api->CreateTensorWithDataAsOrtValue(
            eng->mem, enc_mask.data(), enc_mask.size() * sizeof(int64_t),
            enc_shape, 2, ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, &enc_mask_val), err_buf, err_len)) {
        cleanup();
        return -2;
    }

    const char* enc_in_names[2] = {"input_ids", "attention_mask"};
    const OrtValue* enc_in_vals[2] = {enc_ids_val, enc_mask_val};
    const char* enc_out_names[1] = {"last_hidden_state"};

    if (!check_status(api, api->Run(
            eng->enc, nullptr, enc_in_names, enc_in_vals, 2,
            enc_out_names, 1, &enc_hs_val), err_buf, err_len)) {
        cleanup();
        return -3;
    }

    float dummy_float = 0.0f;
    const int64_t empty_kv_shape[4] = {1, 16, 0, 64};
    if (!check_status(api, api->CreateTensorWithDataAsOrtValue(
            eng->mem, &dummy_float, 0, empty_kv_shape, 4,
            ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &empty_kv), err_buf, err_len)) {
        cleanup();
        return -4;
    }

    int32_t generated_count = 0;
    int64_t last_token = 2;

    for (int step = 0; step < max_len; ++step) {
        int64_t step_ids_buf[2] = {2, tgt_lang_id};
        int64_t step_ids_shape[2] = {1, 2};
        size_t step_ids_len = 2;
        if (step > 0) {
            step_ids_buf[0] = last_token;
            step_ids_shape[1] = 1;
            step_ids_len = 1;
        }

        uint8_t use_cache_val_byte = (step > 0) ? 1 : 0;
        const int64_t bool_shape[1] = {1};

        OrtValue* cur_ids_val = nullptr;
        OrtValue* use_cache_val = nullptr;

        if (!check_status(api, api->CreateTensorWithDataAsOrtValue(
                eng->mem, step_ids_buf, step_ids_len * sizeof(int64_t),
                step_ids_shape, 2, ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, &cur_ids_val), err_buf, err_len) ||
            !check_status(api, api->CreateTensorWithDataAsOrtValue(
                eng->mem, &use_cache_val_byte, sizeof(uint8_t),
                bool_shape, 1, ONNX_TENSOR_ELEMENT_DATA_TYPE_BOOL, &use_cache_val), err_buf, err_len)) {
            if (cur_ids_val) api->ReleaseValue(cur_ids_val);
            if (use_cache_val) api->ReleaseValue(use_cache_val);
            cleanup();
            return -5;
        }

        std::vector<const OrtValue*> dec_in_vals(eng->dec_in_names.size(), nullptr);
        dec_in_vals[eng->idx_input_ids] = cur_ids_val;
        dec_in_vals[eng->idx_enc_hs] = enc_hs_val;
        dec_in_vals[eng->idx_enc_mask] = enc_mask_val;
        dec_in_vals[eng->idx_use_cache] = use_cache_val;
        for (int s = 0; s < kPastCount; ++s) {
            dec_in_vals[eng->idx_past[s]] = owned_kv[s] ? owned_kv[s] : empty_kv;
        }

        std::vector<OrtValue*> dec_outs(eng->dec_out_names.size(), nullptr);
        OrtStatus* run_st = api->Run(
            eng->dec, nullptr,
            eng->dec_in_cstrs.data(), dec_in_vals.data(), dec_in_vals.size(),
            eng->dec_out_cstrs.data(), eng->dec_out_names.size(), dec_outs.data()
        );

        api->ReleaseValue(cur_ids_val);
        api->ReleaseValue(use_cache_val);

        if (!check_status(api, run_st, err_buf, err_len)) {
            for (OrtValue* o : dec_outs) {
                if (o) api->ReleaseValue(o);
            }
            cleanup();
            return -6;
        }

        OrtValue* next_tok_val = dec_outs[eng->idx_next_token];
        OrtTensorTypeAndShapeInfo* info = nullptr;
        int64_t next_id = 2;
        if (check_status(api, api->GetTensorTypeAndShape(next_tok_val, &info), err_buf, err_len)) {
            size_t dim_cnt = 0;
            (void)api->GetDimensionsCount(info, &dim_cnt);
            std::vector<int64_t> dims(dim_cnt, 1);
            (void)api->GetDimensions(info, dims.data(), dim_cnt);
            int64_t total = 1;
            for (int64_t d : dims) total *= d;
            int64_t* tok_ptr = nullptr;
            if (total > 0 && check_status(api, api->GetTensorMutableData(next_tok_val, reinterpret_cast<void**>(&tok_ptr)), err_buf, err_len)) {
                next_id = tok_ptr[total - 1];
            }
            api->ReleaseTensorTypeAndShapeInfo(info);
        }

        // Release non-KV outputs
        api->ReleaseValue(next_tok_val);
        dec_outs[eng->idx_next_token] = nullptr;

        // Swap KV caches cleanly
        for (int l = 0; l < kNumLayers; ++l) {
            int d_k = l * 4 + 0;
            int d_v = l * 4 + 1;
            int e_k = l * 4 + 2;
            int e_v = l * 4 + 3;

            if (owned_kv[d_k]) api->ReleaseValue(owned_kv[d_k]);
            owned_kv[d_k] = dec_outs[eng->idx_present[d_k]];
            dec_outs[eng->idx_present[d_k]] = nullptr;

            if (owned_kv[d_v]) api->ReleaseValue(owned_kv[d_v]);
            owned_kv[d_v] = dec_outs[eng->idx_present[d_v]];
            dec_outs[eng->idx_present[d_v]] = nullptr;

            if (step == 0) {
                if (owned_kv[e_k]) api->ReleaseValue(owned_kv[e_k]);
                owned_kv[e_k] = dec_outs[eng->idx_present[e_k]];
                dec_outs[eng->idx_present[e_k]] = nullptr;

                if (owned_kv[e_v]) api->ReleaseValue(owned_kv[e_v]);
                owned_kv[e_v] = dec_outs[eng->idx_present[e_v]];
                dec_outs[eng->idx_present[e_v]] = nullptr;
            } else {
                if (dec_outs[eng->idx_present[e_k]]) {
                    api->ReleaseValue(dec_outs[eng->idx_present[e_k]]);
                    dec_outs[eng->idx_present[e_k]] = nullptr;
                }
                if (dec_outs[eng->idx_present[e_v]]) {
                    api->ReleaseValue(dec_outs[eng->idx_present[e_v]]);
                    dec_outs[eng->idx_present[e_v]] = nullptr;
                }
            }
        }
        for (OrtValue* o : dec_outs) {
            if (o) api->ReleaseValue(o);
        }

        if (next_id == 2) {
            break;
        }

        out_ids[generated_count++] = next_id;
        last_token = next_id;

        // Guard against pathological 3x consecutive trigram repetition
        if (generated_count >= 12) {
            bool repeated = true;
            for (int k = 0; k < 4; ++k) {
                if (out_ids[generated_count - 1 - k] != out_ids[generated_count - 5 - k] ||
                    out_ids[generated_count - 1 - k] != out_ids[generated_count - 9 - k]) {
                    repeated = false;
                    break;
                }
            }
            if (repeated) {
                generated_count -= 8;
                break;
            }
        }
    }

    *out_len = generated_count;
    cleanup();
    return 0;
}

__attribute__((visibility("default")))
void nllb_destroy(void* handle) {
    delete static_cast<NllbEngine*>(handle);
}

}  // extern "C"
