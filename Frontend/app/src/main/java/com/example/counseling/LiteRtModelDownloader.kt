package com.example.counseling

import android.app.DownloadManager
import android.content.Context
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.security.MessageDigest

data class ModelDownloadSnapshot(
    val status: Int,
    val downloadedBytes: Long,
    val totalBytes: Long,
    val reason: Int = 0,
) {
    val progressPercent: Int?
        get() = modelDownloadPercent(downloadedBytes, totalBytes)

    val isComplete: Boolean get() = status == DownloadManager.STATUS_SUCCESSFUL
    val isFailed: Boolean get() = status == DownloadManager.STATUS_FAILED
}

enum class LiteRtModelOption(
    val title: String,
    val description: String,
    val displaySize: String,
    val fileName: String,
    internal val url: String,
    internal val sha256: String,
    internal val minimumBytes: Long,
) {
    E2B(
        title = "E2B · 빠르고 가벼움",
        description = "대부분의 휴대폰에 추천",
        displaySize = "약 2.1GB",
        fileName = "gemma-4-E2B-it-gpu.litertlm",
        url = "https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm/resolve/6b78abd019e61a1ca4cbe3b212d2c9ce8ff38a94/gemma-4-E2B-it-gpu.litertlm?download=true",
        sha256 = "a53a59001894c58e6bdb5b9b227709f91a2e3e556baa7d85acf9c55402ba5cf5",
        minimumBytes = 1_500_000_000L,
    ),
    E4B(
        title = "E4B · 큰 모델",
        description = "더 많은 저장공간과 메모리 사용",
        displaySize = "약 3.0GB",
        fileName = "gemma-4-E4B-it-gpu.litertlm",
        url = "https://huggingface.co/litert-community/gemma-4-E4B-it-litert-lm/resolve/2eee7ac325f20eb8c9ac1d0e972f7c84663062da/gemma-4-E4B-it-gpu.litertlm?download=true",
        sha256 = "4912bb5a9c30993c51a7711f763212077458529312175df0573a78323a2bb7ff",
        minimumBytes = 2_500_000_000L,
    ),
    ;

    companion object {
        fun fromStoredName(value: String?): LiteRtModelOption =
            entries.firstOrNull { it.name == value } ?: E2B
    }
}

data class ActiveModelDownload(
    val id: Long,
    val model: LiteRtModelOption,
)

internal fun modelDownloadPercent(downloadedBytes: Long, totalBytes: Long): Int? =
    if (downloadedBytes < 0 || totalBytes <= 0) null
    else ((downloadedBytes * 100L) / totalBytes).coerceIn(0L, 100L).toInt()

class LiteRtModelDownloader(context: Context) {
    private val appContext = context.applicationContext
    private val downloadManager = appContext.getSystemService(DownloadManager::class.java)
    private val preferences = appContext.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)

    fun activeDownload(): ActiveModelDownload? {
        val id = preferences.getLong(KEY_DOWNLOAD_ID, -1L).takeIf { it >= 0L } ?: return null
        val model = LiteRtModelOption.fromStoredName(preferences.getString(KEY_MODEL_OPTION, null))
        val snapshot = query(id)
        if (snapshot == null || snapshot.isFailed) {
            forget(ActiveModelDownload(id, model))
            return null
        }
        return ActiveModelDownload(id, model)
    }

    fun start(model: LiteRtModelOption): ActiveModelDownload {
        activeDownload()?.let { return it }
        val target = modelFile(model)
        if (target.exists()) target.delete()
        target.parentFile?.mkdirs()

        val request = DownloadManager.Request(Uri.parse(model.url))
            .setTitle("온마음 상담 모델 ${model.name}")
            .setDescription("기기에서 대화할 모델을 내려받고 있습니다.")
            .setMimeType("application/octet-stream")
            .setAllowedOverRoaming(false)
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setDestinationInExternalFilesDir(
                appContext,
                null,
                "models/${model.fileName}",
            )

        val id = downloadManager.enqueue(request)
        preferences.edit()
            .putLong(KEY_DOWNLOAD_ID, id)
            .putString(KEY_MODEL_OPTION, model.name)
            .apply()
        return ActiveModelDownload(id, model)
    }

    fun query(id: Long): ModelDownloadSnapshot? {
        return downloadManager.query(DownloadManager.Query().setFilterById(id)).use { cursor ->
            if (!cursor.moveToFirst()) return@use null
            ModelDownloadSnapshot(
                status = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS)),
                downloadedBytes = cursor.getLong(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR)),
                totalBytes = cursor.getLong(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_TOTAL_SIZE_BYTES)),
                reason = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON)),
            )
        }
    }

    fun modelFile(model: LiteRtModelOption): File = File(
        appContext.getExternalFilesDir(null),
        "models/${model.fileName}",
    )

    suspend fun verifyModel(model: LiteRtModelOption): Boolean = withContext(Dispatchers.IO) {
        val file = modelFile(model)
        if (!file.isFile || file.length() < model.minimumBytes) return@withContext false
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().buffered(4 * 1024 * 1024).use { input ->
            val buffer = ByteArray(4 * 1024 * 1024)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        digest.digest().joinToString("") { "%02x".format(it) } == model.sha256
    }

    fun forget(download: ActiveModelDownload) {
        if (preferences.getLong(KEY_DOWNLOAD_ID, -1L) == download.id) {
            preferences.edit()
                .remove(KEY_DOWNLOAD_ID)
                .remove(KEY_MODEL_OPTION)
                .apply()
        }
    }

    companion object {
        private const val PREFERENCES = "litert_model_download"
        private const val KEY_DOWNLOAD_ID = "download_id"
        private const val KEY_MODEL_OPTION = "model_option"
    }
}
