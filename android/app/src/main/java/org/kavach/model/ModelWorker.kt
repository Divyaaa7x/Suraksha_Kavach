package org.kavach.model

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import org.kavach.BuildConfig
import java.io.File
import java.util.concurrent.TimeUnit

private const val DOWNLOAD = "model-download"
private const val PERIODIC = "model-check"

/** Android side of model delivery: scheduling, network constraint and the user's controls. */
object ModelWork {
    private var shared: ModelStore? = null
    internal val runLock = Any()

    @Synchronized
    fun store(context: Context): ModelStore =
        shared ?: ModelStore(File(context.applicationContext.filesDir, "models")).also { shared = it }

    /** Called on every app start. Does nothing while the user has paused downloads. */
    fun start(context: Context) {
        val status = store(context).status.value
        if (status.paused) return
        schedulePeriodic(context)
        val settled = status.state == ModelState.READY || status.state == ModelState.ROLLBACK_ACTIVE
        if (!settled || status.active == null) enqueue(context, ExistingWorkPolicy.KEEP)
    }

    fun pause(context: Context) {
        store(context).update { it.copy(paused = true, state = ModelState.PAUSED, detail = "") }
        WorkManager.getInstance(context).cancelUniqueWork(DOWNLOAD)
        WorkManager.getInstance(context).cancelUniqueWork(PERIODIC)
    }

    /** Also the Resume button: clears a pause and any rolled-back version, then checks again. */
    fun retry(context: Context) {
        store(context).update { it.copy(paused = false, badSha = "") }
        schedulePeriodic(context)
        enqueue(context, ExistingWorkPolicy.REPLACE)
    }

    fun setWifiOnly(context: Context, wifiOnly: Boolean) {
        val status = store(context).update { it.copy(wifiOnly = wifiOnly) }
        if (status.paused) return
        schedulePeriodic(context)
        if (status.state != ModelState.READY || status.active == null) enqueue(context, ExistingWorkPolicy.REPLACE)
    }

    private fun constraints(context: Context) = Constraints.Builder()
        .setRequiredNetworkType(if (store(context).status.value.wifiOnly) NetworkType.UNMETERED else NetworkType.CONNECTED)
        .build()

    private fun networkAllows(context: Context): Boolean {
        val manager = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val caps = manager.getNetworkCapabilities(manager.activeNetwork) ?: return false
        return caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
            (!store(context).status.value.wifiOnly || caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED))
    }

    private fun enqueue(context: Context, policy: ExistingWorkPolicy) {
        val online = networkAllows(context)
        store(context).update {
            it.copy(state = if (online) ModelState.QUEUED else ModelState.PENDING_NETWORK, detail = "")
        }
        WorkManager.getInstance(context).enqueueUniqueWork(DOWNLOAD, policy,
            OneTimeWorkRequestBuilder<ModelWorker>().setConstraints(constraints(context)).build())
    }

    private fun schedulePeriodic(context: Context) {
        WorkManager.getInstance(context).enqueueUniquePeriodicWork(PERIODIC, ExistingPeriodicWorkPolicy.UPDATE,
            PeriodicWorkRequestBuilder<ModelWorker>(1, TimeUnit.DAYS)
                .setInitialDelay(1, TimeUnit.DAYS)
                .setConstraints(constraints(context)).build())
    }
}

class ModelWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        val context = applicationContext
        val trust = runCatching {
            ModelTrust.parse(context.assets.open("model_trust.json").use { String(it.readBytes(), Charsets.UTF_8) })
        }.getOrNull()
        val delivery = ModelDelivery(ModelWork.store(context), BuildConfig.MODEL_REGISTRY_URL, trust,
            BuildConfig.VERSION_CODE, BuildConfig.DEBUG) { context.filesDir.usableSpace }
        return when (synchronized(ModelWork.runLock) { delivery.run { isStopped } }) {
            ModelState.FAILED_RETRYABLE, ModelState.INSUFFICIENT_STORAGE, ModelState.PENDING_NETWORK -> Result.retry()
            else -> Result.success()
        }
    }
}
