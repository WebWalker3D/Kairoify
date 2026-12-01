/*
 * Copyright (c) 2026 WebWalker3D. All Rights Reserved.
 *
 * The contents of this file are subject to the Common Public Attribution License
 * Version 1.0 (the "License"); you may not use this file except in compliance with
 * the License. You may obtain a copy of the License at
 * https://github.com/WebWalker3D/Kairoify/blob/main/LICENSE. The License is based on
 * the Mozilla Public License Version 1.1 but Sections 14 and 15 have been added to
 * cover use of software over a computer network and provide for limited attribution
 * for the Original Developer. In addition, Exhibit A has been modified to be
 * consistent with Exhibit B.
 *
 * Software distributed under the License is distributed on an "AS IS" basis, WITHOUT
 * WARRANTY OF ANY KIND, either express or implied. See the License for the specific
 * language governing rights and limitations under the License.
 *
 * The Original Code is Kairoify. The Initial Developer of the Original Code is
 * WebWalker3D. Attribution information: see NOTICE.md.
 */
package icu.kairo.kairoify.core.player

import android.net.ConnectivityManager
import android.os.Bundle
import android.net.Network
import android.net.NetworkCapabilities
import androidx.annotation.OptIn
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Metadata
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.datasource.ResolvingDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.extractor.metadata.icy.IcyInfo
import androidx.media3.session.LibraryResult
import androidx.media3.session.MediaLibraryService
import androidx.media3.session.MediaSession
import androidx.media3.session.SessionCommand
import androidx.media3.session.SessionError
import androidx.media3.session.SessionResult
import com.google.common.collect.ImmutableList
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture
import icu.kairo.kairoify.core.model.MediaRef
import icu.kairo.kairoify.core.model.Track
import icu.kairo.kairoify.core.source.findSameSong
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.withTimeoutOrNull
import icu.kairo.kairoify.core.source.SourceException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.guava.future
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking

/** Background playback: notification, lock screen, Bluetooth and Android Auto all talk to this session. */
@OptIn(UnstableApi::class)
class PlaybackService : MediaLibraryService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val liveRetry = LiveRetry(scope)
    private lateinit var deps: PlayerDependencies
    private lateinit var player: ExoPlayer
    private lateinit var tree: LibraryTree
    private lateinit var resolver: StreamResolver
    private var session: MediaLibrarySession? = null
    private var lastReportedId: String? = null
    private var refreshedMediaId: String? = null
    private var skipsInARow = 0
    private val triedElsewhere = mutableSetOf<String>()
    private val networkWatcher = NetworkWatcher()
    private lateinit var effects: AudioEffects
    private var soundListener: android.content.SharedPreferences.OnSharedPreferenceChangeListener? = null
    private lateinit var outputs: AudioOutputs
    private var stopWatchingOutputs: (() -> Unit)? = null

    /** The speaker picked in the app's "Play on", or [OutputCommand.AUTOMATIC] to go where Android sends music. */
    private var chosenOutput = OutputCommand.AUTOMATIC

    override fun onCreate() {
        super.onCreate()
        deps = (application as PlayerDependencies.Provider).playerDependencies
        tree = LibraryTree(deps.sourceRegistry) { deps.favoriteItems() }
        resolver = StreamResolver(deps.sourceRegistry)
        val http = DefaultHttpDataSource.Factory()
            .setUserAgent(deps.userAgent)
            .setAllowCrossProtocolRedirects(true)
        // Streams are resolved when the player first reads from them, on its loading thread, so a queue of any
        // length starts at once and the next item is resolved while the current one plays.
        val streams = ResolvingDataSource.Factory(DefaultDataSource.Factory(this, http)) { spec ->
            resolveDataSpec(spec) { ref -> runBlocking { resolver.resolve(ref) } }
        }
        player = ExoPlayer.Builder(this)
            .setMediaSourceFactory(DefaultMediaSourceFactory(streams).setLoadErrorHandlingPolicy(ResolveAwareLoadErrorPolicy()))
            .setAudioAttributes(
                AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build(),
                true,
            )
            .setHandleAudioBecomingNoisy(true)
            .setWakeMode(C.WAKE_MODE_NETWORK)
            .build()
        player.addListener(PlayerEvents())
        val sound = SoundSettings(this)
        effects = AudioEffects(sound)
        effects.attach(player.audioSessionId)
        soundListener = sound.listen { effects.apply() }
        session = MediaLibrarySession.Builder(this, PresetSkipPlayer(player), SessionCallback()).build()
        outputs = AudioOutputs(this)
        // A picked speaker that disconnects hands music back to Android's choice (and "Play on" says so).
        stopWatchingOutputs = outputs.watch {
            if (chosenOutput != OutputCommand.AUTOMATIC && outputs.device(chosenOutput) == null) chooseOutput(OutputCommand.AUTOMATIC)
        }
        getSystemService(ConnectivityManager::class.java).registerDefaultNetworkCallback(networkWatcher)
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaLibrarySession? = session

    override fun onDestroy() {
        runCatching { getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(networkWatcher) }
        scope.cancel()
        if (::effects.isInitialized) effects.release()
        stopWatchingOutputs?.invoke()
        session?.run {
            player.release()
            release()
        }
        session = null
        super.onDestroy()
    }

    /** Plays on the speaker with [id] ([OutputCommand.AUTOMATIC]: wherever Android routes music), and tells the app. */
    private fun chooseOutput(id: Int) {
        val device = if (id == OutputCommand.AUTOMATIC) null else outputs.device(id)
        chosenOutput = device?.id ?: OutputCommand.AUTOMATIC
        player.setPreferredAudioDevice(device)
        session?.setSessionExtras(Bundle().apply { putInt(OutputCommand.EXTRA_ID, chosenOutput) })
    }

    private inner class SessionCallback : MediaLibrarySession.Callback {
        override fun onConnectAsync(
            session: MediaSession,
            controller: MediaSession.ControllerInfo,
        ): ListenableFuture<MediaSession.ConnectionResult> {
            val usual = MediaSession.ConnectionResult.AcceptedResultBuilder(session, controller).build()
            // Only Kairoify's own screens pick the speaker; cars, watches and other apps get the usual commands.
            if (controller.packageName != packageName) return Futures.immediateFuture(usual)
            return Futures.immediateFuture(
                MediaSession.ConnectionResult.AcceptedResultBuilder(session, controller)
                    .setAvailableSessionCommands(usual.availableSessionCommands.buildUpon().add(SessionCommand(OutputCommand.ACTION, Bundle.EMPTY)).build())
                    .setSessionExtras(Bundle().apply { putInt(OutputCommand.EXTRA_ID, chosenOutput) })
                    .build(),
            )
        }

        override fun onCustomCommand(
            session: MediaSession,
            controller: MediaSession.ControllerInfo,
            customCommand: SessionCommand,
            args: Bundle,
        ): ListenableFuture<SessionResult> {
            if (customCommand.customAction != OutputCommand.ACTION) return super.onCustomCommand(session, controller, customCommand, args)
            chooseOutput(args.getInt(OutputCommand.EXTRA_ID, OutputCommand.AUTOMATIC))
            return Futures.immediateFuture(SessionResult(SessionResult.RESULT_SUCCESS))
        }

        override fun onAddMediaItems(
            mediaSession: MediaSession,
            controller: MediaSession.ControllerInfo,
            mediaItems: MutableList<MediaItem>,
        ): ListenableFuture<MutableList<MediaItem>> {
            val playable = mediaItems.mapNotNull(::playable)
            return if (playable.isEmpty()) nothingPlayable() else Futures.immediateFuture(playable.toMutableList())
        }

        override fun onSetMediaItems(
            mediaSession: MediaSession,
            controller: MediaSession.ControllerInfo,
            mediaItems: MutableList<MediaItem>,
            startIndex: Int,
            startPositionMs: Long,
        ): ListenableFuture<MediaSession.MediaItemsWithStartPosition> {
            // A favorite picked in a car browser plays the whole Favorites folder from there, like radio presets.
            val favoritesQueue = mediaItems.singleOrNull()?.let { tree.queueFor(it.mediaId) }
            if (favoritesQueue != null) {
                val items = favoritesQueue.first.mapNotNull(::playable)
                if (items.size == favoritesQueue.first.size) {
                    return Futures.immediateFuture(MediaSession.MediaItemsWithStartPosition(items, favoritesQueue.second, startPositionMs))
                }
            }
            // Voice "play …" and play-from-URI requests arrive with an empty id; refuse them instead of crashing.
            val playable = mediaItems.mapNotNull(::playable)
            if (playable.isEmpty()) return nothingPlayable()
            val start = if (playable.size == mediaItems.size) startIndex else 0
            return Futures.immediateFuture(MediaSession.MediaItemsWithStartPosition(playable, start, startPositionMs))
        }

        override fun onGetLibraryRoot(
            session: MediaLibrarySession,
            browser: MediaSession.ControllerInfo,
            params: LibraryParams?,
        ): ListenableFuture<LibraryResult<MediaItem>> = Futures.immediateFuture(LibraryResult.ofItem(LibraryTree.root(), params))

        override fun onGetChildren(
            session: MediaLibrarySession,
            browser: MediaSession.ControllerInfo,
            parentId: String,
            page: Int,
            pageSize: Int,
            params: LibraryParams?,
        ): ListenableFuture<LibraryResult<ImmutableList<MediaItem>>> = scope.future {
            LibraryResult.ofItemList(tree.children(parentId), params)
        }

        override fun onGetItem(
            session: MediaLibrarySession,
            browser: MediaSession.ControllerInfo,
            mediaId: String,
        ): ListenableFuture<LibraryResult<MediaItem>> = Futures.immediateFuture(
            tree.item(mediaId)?.let { LibraryResult.ofItem(it, null) } ?: LibraryResult.ofError(SessionError.ERROR_BAD_VALUE),
        )
    }

    private inner class PlayerEvents : Player.Listener {
        override fun onMetadata(metadata: Metadata) {
            val icy = (0 until metadata.length()).map { metadata[it] }.filterIsInstance<IcyInfo>().firstOrNull() ?: return
            val current = player.currentMediaItem ?: return
            val updated = withIcyTitle(current.mediaMetadata, icy.title) ?: return
            player.replaceMediaItem(player.currentMediaItemIndex, current.buildUpon().setMediaMetadata(updated).build())
        }

        override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
            liveRetry.reset()
            refreshedMediaId = null
            val id = mediaItem?.mediaId ?: return
            if (id == lastReportedId) return
            lastReportedId = id
            scope.launch { deps.sourceRegistry.reportPlay(MediaRef.decode(id)) }
        }

        override fun onAudioSessionIdChanged(audioSessionId: Int) = effects.attach(audioSessionId)

        override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {
            if (!playWhenReady) liveRetry.reset()
        }

        override fun onShuffleModeEnabledChanged(shuffleModeEnabled: Boolean) {
            if (shuffleModeEnabled) player.shuffleFromCurrent()
        }

        override fun onPlaybackStateChanged(playbackState: Int) {
            if (playbackState == Player.STATE_READY) {
                liveRetry.onReady()
                skipsInARow = 0
            }
            if (player.mediaItemCount == 0) lastReportedId = null
        }

        override fun onPlayerError(error: PlaybackException) {
            val item = player.currentMediaItem ?: return
            val ref = MediaItems.refOf(item)
            val failure = error.resolveFailure()?.reason
            failure?.let { tellControllers(resolveFailureMessage(it, sourceName(ref))) }
            if (item.mediaMetadata.mediaType == MediaMetadata.MEDIA_TYPE_RADIO_STATION) {
                // A station that is gone stays gone; only network-type trouble is worth retrying.
                if (failure == null || failure is SourceException.Unavailable) {
                    liveRetry.onError(error.errorCode) {
                        player.restartCurrent()
                        player.play()
                    }
                }
                return
            }
            val refreshed = refreshedMediaId == item.mediaId
            val why = failure?.let { resolveFailureMessage(it, sourceName(ref)) } ?: playbackErrorMessage(error.errorCode, isLive = false)
            val recovery = trackRecovery(error.errorCode, failure, refreshed, player.hasNextMediaItem(), skipsInARow)
            val offline = failure == null && LiveRetryPolicy.isNetworkError(error.errorCode)
            val wanted = MediaItems.itemOf(item) as? Track
            // Before skipping or stopping, look for the same song on another service, once per song.
            if (recovery != Recovery.REFRESH_URL && !offline && wanted != null && triedElsewhere.add(item.mediaId)) {
                val index = player.currentMediaItemIndex
                tellControllers("“${wanted.title}” didn't play on ${sourceName(ref)}. Looking for it elsewhere…")
                scope.launch {
                    val other = findElsewhere(wanted)
                    if (player.currentMediaItemIndex != index || player.currentMediaItem?.mediaId != item.mediaId) return@launch
                    if (other != null) {
                        player.replaceMediaItem(index, MediaItems.forPlayer(MediaItems.fromItem(other)))
                        player.prepare()
                        player.play()
                        tellControllers("Playing “${wanted.title}” from ${sourceName(other.ref)} instead.")
                    } else {
                        recover(item, recovery, why)
                    }
                }
                return
            }
            recover(item, recovery, why)
        }

        private fun recover(item: MediaItem, recovery: Recovery, why: String) {
            val ref = MediaItems.refOf(item)
            when (recovery) {
                Recovery.REFRESH_URL -> {
                    refreshedMediaId = item.mediaId
                    resolver.invalidate(ref)
                    player.prepare()
                }
                Recovery.SKIP -> {
                    skipsInARow++
                    tellControllers("Skipped “${item.mediaMetadata.title}”: $why")
                    player.seekToNextMediaItem()
                    player.prepare()
                    player.play()
                }
                Recovery.STOP -> if (skipsInARow >= MAX_SKIPS_IN_A_ROW) {
                    tellControllers("Stopped after $MAX_SKIPS_IN_A_ROW songs in a row couldn't play. $why")
                }
            }
        }
    }

    /** Fills in metadata browsers left out, then swaps the stream for a placeholder resolved at play time. */
    private fun playable(requested: MediaItem): MediaItem? {
        val item = if (requested.mediaMetadata.title == null) tree.item(requested.mediaId) ?: requested else requested
        return MediaItems.forPlayerOrNull(item)
    }

    private fun <T> nothingPlayable(): ListenableFuture<T> =
        Futures.immediateFailedFuture(UnsupportedOperationException("Nothing playable in that request"))

    private fun tellControllers(message: String) {
        val current = session ?: return
        current.connectedControllers.forEach { current.sendError(it, SessionError(SessionError.ERROR_IO, message)) }
    }

    /** Brings a live stream back by itself when the phone finds a working network again (tunnels, lifts, dead zones). */
    private inner class NetworkWatcher : ConnectivityManager.NetworkCallback() {
        override fun onCapabilitiesChanged(network: Network, capabilities: NetworkCapabilities) {
            if (!capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) return
            scope.launch {
                val live = player.currentMediaItem?.mediaMetadata?.mediaType == MediaMetadata.MEDIA_TYPE_RADIO_STATION
                if (shouldResumeOnNetworkBack(live, player.playWhenReady, player.playbackState, player.playerError?.errorCode)) {
                    liveRetry.reset()
                    player.restartCurrent()
                }
            }
        }
    }

    private suspend fun findElsewhere(wanted: Track): Track? = try {
        withTimeoutOrNull(FALLBACK_TIMEOUT_MILLIS) { deps.sourceRegistry.findSameSong(wanted) }
    } catch (e: CancellationException) {
        throw e
    } catch (_: Exception) {
        null
    }

    private fun sourceName(ref: MediaRef): String =
        deps.sourceRegistry.sources.firstOrNull { it.info.id == ref.sourceId }?.info?.displayName ?: "that service"
}

/** How long to look for a failed song on other services before skipping it. */
private const val FALLBACK_TIMEOUT_MILLIS = 15_000L
