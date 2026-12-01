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
package icu.kairo.kairoify.ui.player

import android.content.ActivityNotFoundException
import android.content.Intent
import android.provider.Settings
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import icu.kairo.kairoify.core.player.AudioOutput
import icu.kairo.kairoify.core.player.AudioOutputs
import icu.kairo.kairoify.core.player.OutputKind
import icu.kairo.kairoify.core.player.activeOutput
import icu.kairo.kairoify.player.PlayerConnection
import icu.kairo.kairoify.ui.icons.KairoifyIcons

/** The speakers right now and which one is playing, kept up to date as they connect and go. */
private data class Speakers(val all: List<AudioOutput>, val active: AudioOutput?)

@Composable
private fun rememberSpeakers(player: PlayerConnection): Speakers {
    val context = LocalContext.current
    val outputs = remember { AudioOutputs(context.applicationContext) }
    var all by remember { mutableStateOf(outputs.current()) }
    var routed by remember { mutableStateOf(outputs.routedId()) }
    DisposableEffect(outputs) {
        val stop = outputs.watch {
            all = outputs.current()
            routed = outputs.routedId()
        }
        onDispose { stop() }
    }
    val chosen by player.chosenOutput.collectAsState()
    return Speakers(all, activeOutput(all, chosen, routed))
}

/** The player's "Play on" button: the speaker playing now; it opens the list of speakers to pick from. */
@Composable
fun PlayOnButton(player: PlayerConnection) {
    val speakers = rememberSpeakers(player)
    var open by remember { mutableStateOf(false) }
    val active = speakers.active
    val elsewhere = active != null && active.kind != OutputKind.PHONE
    val tint = if (elsewhere) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant
    TextButton(onClick = { open = true }) {
        Icon(active?.let { iconFor(it.kind) } ?: KairoifyIcons.Speaker, contentDescription = null, tint = tint, modifier = Modifier.size(20.dp))
        Text(
            if (elsewhere) "Playing on ${active!!.name}" else "Play on…",
            color = tint,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.padding(start = 8.dp),
        )
    }
    if (open) PlayOnSheet(player, speakers, onDismiss = { open = false })
}

/** Spotify-style speaker picker: the one playing now, the others connected, and how to add a Bluetooth one. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PlayOnSheet(player: PlayerConnection, speakers: Speakers, onDismiss: () -> Unit) {
    val context = LocalContext.current
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().padding(bottom = 24.dp)) {
            speakers.active?.let { active ->
                Text("Current device", style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(horizontal = 24.dp))
                SpeakerRow(active, current = true, onClick = onDismiss)
                HorizontalDivider(Modifier.padding(vertical = 8.dp))
            }
            val others = speakers.all.filter { it.id != speakers.active?.id }
            if (others.isNotEmpty()) {
                Text("Select a device", style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(horizontal = 24.dp))
                others.forEach { output ->
                    SpeakerRow(output, current = false) {
                        // Always the device itself: clearing the choice doesn't move a playing stream back on some
                        // phones (a Galaxy S22 kept playing on its speaker), so "follow Android" is never sent from here.
                        player.chooseOutput(output.id)
                        onDismiss()
                    }
                }
            }
            Row(
                Modifier.fillMaxWidth().clickable {
                    try {
                        context.startActivity(Intent(Settings.ACTION_BLUETOOTH_SETTINGS))
                    } catch (_: ActivityNotFoundException) {
                        context.startActivity(Intent(Settings.ACTION_SETTINGS))
                    }
                }.padding(horizontal = 24.dp, vertical = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Icon(KairoifyIcons.Bluetooth, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                Column {
                    Text("Connect a Bluetooth speaker", style = MaterialTheme.typography.bodyLarge)
                    Text(
                        "Opens the phone's Bluetooth settings. Back here, it shows in this list.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            Text(
                "Amazon Echo or another smart speaker? Put it in pairing mode (say “Alexa, pair Bluetooth”), " +
                    "connect it in Bluetooth settings, and pick it here.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(horizontal = 24.dp, vertical = 8.dp),
            )
        }
    }
}

@Composable
private fun SpeakerRow(output: AudioOutput, current: Boolean, onClick: () -> Unit) {
    val color = if (current) MaterialTheme.colorScheme.primary else Color.Unspecified
    Row(
        Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 24.dp, vertical = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Icon(iconFor(output.kind), contentDescription = null, tint = if (current) color else MaterialTheme.colorScheme.onSurfaceVariant)
        Column(Modifier.weight(1f)) {
            Text(
                output.name,
                style = MaterialTheme.typography.bodyLarge,
                fontWeight = if (current) FontWeight.SemiBold else null,
                color = color,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(kindLabel(output.kind), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if (current) Icon(Icons.Filled.Check, contentDescription = "Playing here", tint = color)
    }
}

private fun iconFor(kind: OutputKind): ImageVector = when (kind) {
    OutputKind.PHONE -> KairoifyIcons.Smartphone
    OutputKind.WIRED -> KairoifyIcons.Headphones
    OutputKind.BLUETOOTH -> KairoifyIcons.Bluetooth
    OutputKind.USB -> KairoifyIcons.Speaker
    OutputKind.TV -> KairoifyIcons.Tv
}

private fun kindLabel(kind: OutputKind): String = when (kind) {
    OutputKind.PHONE -> "Phone speaker"
    OutputKind.WIRED -> "Wired"
    OutputKind.BLUETOOTH -> "Bluetooth"
    OutputKind.USB -> "USB"
    OutputKind.TV -> "HDMI"
}
