package com.vyomweb.offline_translator

import android.os.Handler
import android.os.Looper
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.Executors

class MainActivity : FlutterActivity() {
    companion object {
        init {
            // Preload sherpa_onnx's libonnxruntime.so so libnllb_ort.so finds it via dlopen
            try {
                System.loadLibrary("onnxruntime")
            } catch (_: Throwable) {
            }
            try {
                System.loadLibrary("nllb_ort")
            } catch (_: Throwable) {
            }
        }
    }

    private val ioExecutor = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            "com.vyomweb.offline_translator/assets"
        ).setMethodCallHandler { call, result ->
            when (call.method) {
                "copyAssetToFile" -> {
                    val assetPath = call.argument<String>("assetPath")
                    val destPath = call.argument<String>("destPath")
                    if (assetPath.isNullOrEmpty() || destPath.isNullOrEmpty()) {
                        result.error("ARG_ERROR", "Missing assetPath or destPath", null)
                        return@setMethodCallHandler
                    }
                    ioExecutor.execute {
                        try {
                            val bytes = copyAssetStreaming("flutter_assets/$assetPath", destPath)
                            mainHandler.post { result.success(bytes) }
                        } catch (t: Throwable) {
                            mainHandler.post {
                                result.error("COPY_ERROR", t.message ?: "Asset copy failed", null)
                            }
                        }
                    }
                }
                else -> result.notImplemented()
            }
        }
    }

    private fun copyAssetStreaming(flutterAssetKey: String, destPath: String): Long {
        val destFile = File(destPath)
        destFile.parentFile?.mkdirs()
        if (destFile.exists() && destFile.length() > 0L) {
            return destFile.length()
        }
        val tmpFile = File("$destPath.tmp")
        var total = 0L
        assets.open(flutterAssetKey).use { input ->
            FileOutputStream(tmpFile).use { output ->
                val buf = ByteArray(262144) // 256 KB buffer -> zero OOM even on 250 MB blobs
                while (true) {
                    val read = input.read(buf)
                    if (read <= 0) break
                    output.write(buf, 0, read)
                    total += read
                }
                output.fd.sync()
            }
        }
        if (destFile.exists()) {
            destFile.delete()
        }
        if (!tmpFile.renameTo(destFile)) {
            throw RuntimeException("Failed renaming $tmpFile to $destFile")
        }
        return total
    }
}
