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

import android.media.AudioDeviceInfo
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class AudioOutputsTest {
    private val phone = RawOutput(2, AudioDeviceInfo.TYPE_BUILTIN_SPEAKER, "SM-S921B")
    private val earpiece = RawOutput(1, AudioDeviceInfo.TYPE_BUILTIN_EARPIECE, "SM-S921B")
    private val echo = RawOutput(7, AudioDeviceInfo.TYPE_BLUETOOTH_A2DP, "Echo Dot-4KD")
    private val echoCalls = RawOutput(8, AudioDeviceInfo.TYPE_BLUETOOTH_SCO, "Echo Dot-4KD")

    @Test
    fun `offers the phone first, named for people, and leaves out the earpiece and call audio`() {
        val outputs = outputsOf(listOf(echo, earpiece, echoCalls, phone), phoneModel = "SM-S921B")
        assertEquals(
            listOf(AudioOutput(2, OutputKind.PHONE, "This phone"), AudioOutput(7, OutputKind.BLUETOOTH, "Echo Dot-4KD")),
            outputs,
        )
    }

    @Test
    fun `a device listed twice shows once`() {
        val buds = RawOutput(9, AudioDeviceInfo.TYPE_BLE_HEADSET, "Buds")
        val budsAgain = RawOutput(10, AudioDeviceInfo.TYPE_BLE_SPEAKER, "Buds")
        assertEquals(listOf(9), outputsOf(listOf(buds, budsAgain)).map { it.id })
    }

    @Test
    fun `devices without a name get one`() {
        val outputs = outputsOf(
            listOf(RawOutput(3, AudioDeviceInfo.TYPE_WIRED_HEADPHONES, "SM-S921B"), RawOutput(4, AudioDeviceInfo.TYPE_USB_HEADSET, " ")),
            phoneModel = "SM-S921B",
        )
        assertEquals(listOf("Headphones", "USB audio"), outputs.map { it.name })
    }

    @Test
    fun `the picked speaker wins while connected, then Android's route, then Bluetooth over the phone`() {
        val outputs = outputsOf(listOf(phone, echo))
        assertEquals(2, activeOutput(outputs, chosenId = 2, routedId = 7)?.id)
        assertEquals(7, activeOutput(outputs, chosenId = 99, routedId = 7)?.id)
        assertEquals(2, activeOutput(outputs, chosenId = OutputCommand.AUTOMATIC, routedId = 2)?.id)
        assertEquals(7, activeOutput(outputs, chosenId = OutputCommand.AUTOMATIC, routedId = null)?.id)
        assertNull(activeOutput(emptyList(), OutputCommand.AUTOMATIC, null))
    }
}
