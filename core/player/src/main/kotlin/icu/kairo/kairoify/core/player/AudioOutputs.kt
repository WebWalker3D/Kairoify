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

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioAttributes
import android.media.AudioDeviceCallback
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.Looper

/** What kind of thing a speaker is, for its icon and for guessing which one Android plays on. */
enum class OutputKind { PHONE, WIRED, BLUETOOTH, USB, TV }

/** A speaker Kairoify can play on right now: the phone, headphones, a connected Bluetooth speaker (an Echo too)… */
data class AudioOutput(val id: Int, val kind: OutputKind, val name: String)

/** One of Android's output devices, as [AudioManager] reports it. */
data class RawOutput(val id: Int, val type: Int, val productName: String)

/** The custom session command that picks the speaker, and the session extra that says which one is picked. */
object OutputCommand {
    const val ACTION = "icu.kairo.kairoify.SET_OUTPUT"

    /** An [AudioOutput.id], or [AUTOMATIC] to follow Android's own choice. */
    const val EXTRA_ID = "outputId"
    const val AUTOMATIC = 0
}

/** Which kind of speaker a device type is; null for ones that aren't for music (the earpiece, call audio, buses). */
@SuppressLint("InlinedApi") // Constants only; a phone too old for one never reports it.
fun outputKindOf(type: Int): OutputKind? = when (type) {
    AudioDeviceInfo.TYPE_BUILTIN_SPEAKER -> OutputKind.PHONE
    AudioDeviceInfo.TYPE_WIRED_HEADPHONES, AudioDeviceInfo.TYPE_WIRED_HEADSET, AudioDeviceInfo.TYPE_LINE_ANALOG,
    AudioDeviceInfo.TYPE_LINE_DIGITAL, AudioDeviceInfo.TYPE_AUX_LINE, AudioDeviceInfo.TYPE_DOCK -> OutputKind.WIRED
    AudioDeviceInfo.TYPE_BLUETOOTH_A2DP, AudioDeviceInfo.TYPE_BLE_HEADSET, AudioDeviceInfo.TYPE_BLE_SPEAKER,
    AudioDeviceInfo.TYPE_BLE_BROADCAST -> OutputKind.BLUETOOTH
    AudioDeviceInfo.TYPE_USB_DEVICE, AudioDeviceInfo.TYPE_USB_HEADSET, AudioDeviceInfo.TYPE_USB_ACCESSORY -> OutputKind.USB
    AudioDeviceInfo.TYPE_HDMI, AudioDeviceInfo.TYPE_HDMI_ARC, AudioDeviceInfo.TYPE_HDMI_EARC -> OutputKind.TV
    else -> null
}

/**
 * The speakers to offer, the phone first. A device Android lists twice (an LE Audio headset's two roles, a dock's
 * two lines) shows once. The phone's own model name is no help ("SM-S921B"), so it is "This phone".
 */
fun outputsOf(raw: List<RawOutput>, phoneModel: String = ""): List<AudioOutput> = raw
    .mapNotNull { device ->
        val kind = outputKindOf(device.type) ?: return@mapNotNull null
        AudioOutput(device.id, kind, nameOf(kind, device.productName.trim().takeUnless { it == phoneModel }.orEmpty()))
    }
    .distinctBy { it.kind to it.name }
    .sortedBy { if (it.kind == OutputKind.PHONE) 0 else 1 }

/** Built-in devices carry the phone's model as their name, so [product] arrives blank for those. */
private fun nameOf(kind: OutputKind, product: String): String {
    return when (kind) {
        OutputKind.PHONE -> "This phone"
        OutputKind.WIRED -> product.ifEmpty { "Headphones" }
        OutputKind.BLUETOOTH -> product.ifEmpty { "Bluetooth speaker" }
        OutputKind.USB -> product.ifEmpty { "USB audio" }
        OutputKind.TV -> product.ifEmpty { "TV" }
    }
}

/**
 * The speaker music is coming out of: the one picked in Kairoify while it is still connected, else the one Android
 * says it routes music to, else Android's usual order (Bluetooth over headphones over USB over a TV over the phone).
 */
fun activeOutput(outputs: List<AudioOutput>, chosenId: Int, routedId: Int?): AudioOutput? =
    outputs.firstOrNull { it.id == chosenId }
        ?: outputs.firstOrNull { it.id == routedId }
        ?: outputs.minByOrNull {
            when (it.kind) {
                OutputKind.BLUETOOTH -> 0
                OutputKind.WIRED -> 1
                OutputKind.USB -> 2
                OutputKind.TV -> 3
                OutputKind.PHONE -> 4
            }
        }

/** The phone's speakers as they come and go. */
class AudioOutputs(context: Context) {
    private val audio = context.getSystemService(AudioManager::class.java)

    fun current(): List<AudioOutput> = outputsOf(
        audio.getDevices(AudioManager.GET_DEVICES_OUTPUTS).map { RawOutput(it.id, it.type, it.productName?.toString().orEmpty()) },
        Build.MODEL,
    )

    /** The device Android itself would send music to; null before Android 13, which doesn't say. */
    fun routedId(): Int? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        val music = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).build()
        runCatching { audio.getAudioDevicesForAttributes(music).firstOrNull()?.id }.getOrNull()
    } else {
        null
    }

    /** The device with [id] while it is connected, for handing to the player. */
    fun device(id: Int): AudioDeviceInfo? = audio.getDevices(AudioManager.GET_DEVICES_OUTPUTS).firstOrNull { it.id == id }

    /** Calls [onChange] on the main thread whenever a speaker connects or goes; the returned function stops it. */
    fun watch(onChange: () -> Unit): () -> Unit {
        val callback = object : AudioDeviceCallback() {
            override fun onAudioDevicesAdded(addedDevices: Array<out AudioDeviceInfo>) = onChange()
            override fun onAudioDevicesRemoved(removedDevices: Array<out AudioDeviceInfo>) = onChange()
        }
        audio.registerAudioDeviceCallback(callback, Handler(Looper.getMainLooper()))
        return { audio.unregisterAudioDeviceCallback(callback) }
    }
}
