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
plugins {
    application
    alias(libs.plugins.kotlin.jvm)
    alias(libs.plugins.kotlin.serialization)
}
application { mainClass.set("CatalogKt") }
kotlin {
    jvmToolchain(21)
    sourceSets.main {
        for (module in listOf("model", "source-api", "network", "ytdlp")) {
            kotlin.srcDir("../core/$module/src/main/kotlin")
        }
        file("../sources").listFiles()!!.filter { it.isDirectory }.forEach {
            kotlin.srcDir(it.resolve("src/main/kotlin"))
        }
        kotlin.srcDir("../core/transcribe/src/main/kotlin")
        kotlin.srcDir("../app/src/main/java")
        kotlin.include("Catalog.kt", "**/core/model/**", "**/core/network/**", "**/core/source/**", "**/core/ytdlp/**", "**/SpeechModel.kt", "**/source/**", "**/BrowseTopics.kt",
            "**/FreeRadio.kt", "**/PlaylistImporter.kt")
        kotlin.exclude("**/ChaquopyCall.kt", "**/EngineUpdater.kt")
    }
}
dependencies {
    implementation(libs.okhttp)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.kotlinx.coroutines.core)
}
