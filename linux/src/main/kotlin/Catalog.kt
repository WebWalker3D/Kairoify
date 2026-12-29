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
import icu.kairo.kairoify.source.lyrics.LrcLib
import icu.kairo.kairoify.source.lyrics.CaptionFinder
import icu.kairo.kairoify.source.listenbrainz.SimilarArtists
import icu.kairo.kairoify.source.radioparadise.RadioParadiseSource
import icu.kairo.kairoify.source.nightride.NightrideSource
import icu.kairo.kairoify.source.wavlake.WavlakeSource
import icu.kairo.kairoify.source.podcasts.PodcastSource
import icu.kairo.kairoify.source.europeana.EuropeanaSource
import icu.kairo.kairoify.source.freesound.FreesoundSource
import icu.kairo.kairoify.source.loc.LocSource
import icu.kairo.kairoify.source.openverse.OpenverseSource
import icu.kairo.kairoify.source.somafm.SomaFmSource
import icu.kairo.kairoify.source.ccmixter.CcMixterSource
import icu.kairo.kairoify.source.archive.ArchiveSource
import icu.kairo.kairoify.source.audius.AudiusSource
import icu.kairo.kairoify.source.jamendo.JamendoSource
import icu.kairo.kairoify.source.hearthis.HearthisSource
import icu.kairo.kairoify.source.wikimedia.WikimediaSource
import icu.kairo.kairoify.source.ytdlp.BandcampSearchApi
import icu.kairo.kairoify.source.ytdlp.MixcloudSearchApi
import icu.kairo.kairoify.source.ytdlp.MixcloudSource
import icu.kairo.kairoify.source.ytdlp.NtsApi
import icu.kairo.kairoify.source.ytdlp.NtsSource
import icu.kairo.kairoify.source.ytdlp.BandcampSource
import icu.kairo.kairoify.source.ytdlp.SoundCloudSource
import icu.kairo.kairoify.source.ytdlp.YouTubeMusicSource
import icu.kairo.kairoify.source.radiobrowser.RadioBrowserServers
import icu.kairo.kairoify.source.radiobrowser.RadioBrowserSource
import icu.kairo.kairoify.source.protocols.IcecastSource
import icu.kairo.kairoify.source.protocols.LinkSource
import icu.kairo.kairoify.source.protocols.FunkwhaleSource
import icu.kairo.kairoify.source.protocols.SubsonicSource
import icu.kairo.kairoify.source.protocols.UpnpSource
import icu.kairo.kairoify.source.protocols.WebDavSource
import icu.kairo.kairoify.core.model.*
import icu.kairo.kairoify.core.network.*
import icu.kairo.kairoify.core.source.*
import icu.kairo.kairoify.core.ytdlp.*
import icu.kairo.kairoify.importing.PlaylistImporter
import icu.kairo.kairoify.player.FreeRadio
import icu.kairo.kairoify.settings.BrowseTopics
import icu.kairo.kairoify.source.protocols.Server
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.*
import java.io.File
import java.util.Locale
import kotlin.system.exitProcess

private fun JsonObject.str(key: String) = get(key)?.jsonPrimitive?.content.orEmpty()
private fun items(rows: List<Item>) = Json.encodeToJsonElement(rows)

// One request per process. Configuration and resolved credentials travel only over pipes.
private suspend fun request(q: JsonObject): JsonElement {
    val client = createHttpClient(kairoifyUserAgent("0.6.1 Linux"), null)
    val config = q.getValue("config").jsonObject
    val cache = File(q.str("cache"))
    val servers = Server.decodeAll(config["servers"]?.toString())
    val links = LinkSource(client) { config["links"]?.jsonArray.orEmpty().map { it.jsonPrimitive.content } }
    val python = PythonCall { function, args ->
        val p = ProcessBuilder("python3", "engine.py", cache.absolutePath).redirectError(ProcessBuilder.Redirect.INHERIT).start()
        p.outputStream.bufferedWriter().use { writer ->
            writer.write(buildJsonArray {
                add(function)
                for (arg in args) add(when (arg) {
                    null -> JsonNull
                    is Number -> JsonPrimitive(arg)
                    else -> JsonPrimitive(arg.toString())
                })
            }.toString())
        }
        p.inputStream.bufferedReader().use { it.readText() }.also { check(p.waitFor() == 0) }
    }
    val engine = YtDlpEngine(python, cache, "qjs")
    val radio = RadioBrowserSource(client, RadioBrowserServers(client)::baseUrl,
        countryCode = { Locale.getDefault().country.takeIf { it.length == 2 } })
    val sources = listOf(
        radio, YouTubeMusicSource(engine), SoundCloudSource(engine),
        BandcampSource(BandcampSearchApi(client), engine), MixcloudSource(MixcloudSearchApi(client), engine),
        NtsSource(NtsApi(client), engine), ArchiveSource(client), AudiusSource(client), HearthisSource(client),
        WikimediaSource(client).withTopics(BrowseTopics.wikimedia),
        JamendoSource(client, { config.str("jamendo") }), RadioParadiseSource(client), SomaFmSource(client),
        NightrideSource(), OpenverseSource(client).withTopics(BrowseTopics.sounds),
        LocSource(client).withTopics(BrowseTopics.libraryOfCongress, shelves = 0),
        PodcastSource(client).withTopics(BrowseTopics.podcasts), WavlakeSource(client),
        ArchiveSource.audiobooks(client), FreesoundSource(client, { config.str("freesound") }).withTopics(BrowseTopics.sounds),
        EuropeanaSource(client, { config.str("europeana") }).withTopics(BrowseTopics.europeana),
        links, SubsonicSource(client, { servers }), WebDavSource(client) { servers },
        FunkwhaleSource(client, { servers }), UpnpSource(client),
        IcecastSource(client, cache.resolve("icecast/directory.tsv")), CcMixterSource(client)
    )
    val registry = SourceRegistry(sources, isEnabled = {
        val id = it.info.id
        val enabled = config["enabled"]?.jsonObject?.get(id)?.jsonPrimitive?.boolean ?: (id !in setOf("icecast", "ccmixter"))
        enabled && (id !in setOf("jamendo", "freesound", "europeana") || config.str(id).isNotBlank())
    })
    val stationsOnly = q.str("op") == "search" && q.str("media_type") == "station"
    val id = q.str("source").ifEmpty {
        if (stationsOnly && q.str("page").isNotEmpty()) radio.info.id else ""
    }
    val query = q.str("query")
    val item by lazy { requireNotNull(ItemJson.decode(q.getValue("item").toString())) }
    val source by lazy { registry.get(id) }
    val page = q.str("page").takeIf { it.isNotEmpty() }?.let(::PageToken)
    fun pageResult(p: Page<Item>) = buildJsonObject {
        put("items", items(p.items))
        put("next", p.next?.value)
    }
    return when (q.str("op")) {
        "model" -> JsonPrimitive(icu.kairo.kairoify.core.transcribe.SpeechModel(client, cache.resolve("speech")).file {}.absolutePath)
        "sources" -> buildJsonArray {
            for (s in sources) addJsonObject {
                put("id", s.info.id)
                put("title", s.info.displayName)
                put("enabled", s in registry.enabledSources())
                put("browse", Capability.BROWSE in s.capabilities)
            }
        }
        "home", "search" -> {
            if (q.str("op") == "search" && LinkSource.isWebAddress(query)) {
                require(links in registry.enabledSources()) { "Links disabled" }
                return pageResult(Page(listOf(links.open(query)), null))
            }
            if (id.isNotEmpty()) require(source in registry.enabledSources()) { "Source disabled" }
            if (page != null) return pageResult(source.search(query, page))
            val rows = mutableListOf<Item>()
            val errors = mutableListOf<String>()
            var next: PageToken? = null
            var stationNext: PageToken? = null
            val only: (MusicSource) -> Boolean = {
                if (id.isNotEmpty()) it.info.id == id
                else !stationsOnly || it.searchKind == ItemKind.STATION || it == links
            }
            if (q.str("op") == "home") registry.home(only).collect { r ->
                when (r) {
                    is SourceResult.Ok -> rows.addAll(r.value.flatMap { it.items })
                    is SourceResult.Failed -> errors.add(r.source.displayName)
                }
            } else registry.search(query, only).collect { r ->
                when (r) {
                    is SourceResult.Ok -> {
                        rows.addAll(r.value.items)
                        if (id.isNotEmpty()) next = r.value.next
                        if (r.source.id == radio.info.id) stationNext = r.value.next
                    }
                    is SourceResult.Failed -> errors.add(r.source.displayName)
                }
            }
            buildJsonObject {
                put("items", items(rows.distinctBy { it.ref }))
                put("errors", Json.encodeToJsonElement(errors))
                put("next", next?.value)
                stationNext?.let { put("stationNext", it.value) }
            }
        }
        "open" -> registry.details(item.ref).let { pageResult(Page(it.folders + it.tracks, null)) }
        "facets" -> buildJsonArray {
            for (kind in FacetKind.entries) for (f in source.facets(kind)) addJsonObject {
                put("title", f.label)
                put("kind", kind.name)
                put("value", when (val n = f.node) {
                    is BrowseNode.Country -> n.code
                    is BrowseNode.Genre -> n.name
                    is BrowseNode.Collection -> n.id
                })
            }
        }
        "browse" -> pageResult(source.browse(when (q.str("kind")) {
            "COUNTRY" -> BrowseNode.Country(query)
            "GENRE" -> BrowseNode.Genre(query)
            else -> BrowseNode.Collection(query)
        }, page))
        "globe" -> buildJsonArray {
            for (p in radio.placedStations()) addJsonObject {
                put("item", Json.encodeToJsonElement<Item>(p.station))
                put("lat", p.lat)
                put("lon", p.lon)
            }
        }
        "radio" -> items(FreeRadio(registry, SimilarArtists(client)::similarTo) {
            it.searchKind != ItemKind.STATION && it.info.id !in setOf("podcasts","librivox","wikimedia","loc","freesound","openverse","europeana")
        }.build(item))
        "related" -> items(registry.related(item.ref))
        "match" -> items(listOfNotNull(registry.findSameSong(item as Track)))
        "import" -> PlaylistImporter(engine::flatSearch, { registry.findSameSong(it, "") }).import(query).let {
            buildJsonObject { put("items", items(it.found)); put("missed", it.missed.size) }
        }
        "words" -> {
            val track = item as Track
            val finder = CaptionFinder(client)
            val captions = when (track.ref.sourceId) {
                "wikimedia" -> finder.wikimedia(track.ref.itemId)
                "archive", "librivox" -> finder.internetArchive(track.ref.itemId)
                else -> null
            }
            val words = captions ?: mainArtist(track)?.let { LrcLib(client).find(it, track.title, track.durationMillis) }
            buildJsonObject {
                put("credit", words?.credit)
                put("plain", words?.plain)
                putJsonArray("lines") {
                    words?.lines?.forEach { addJsonArray { add(it.atMillis); add(it.text) } }
                }
            }
        }
        "resolve" -> registry.resolve(item.ref).let {
            buildJsonObject {
                put("url", it.url)
                put("headers", Json.encodeToJsonElement(it.headers))
                put("live", it.isLive)
            }
        }
        else -> error("Unknown operation")
    }
}

fun main() {
    try {
        println(runBlocking { request(Json.parseToJsonElement(readln()).jsonObject) })
    } catch (e: Exception) {
        System.err.println(e.message ?: "Catalog unavailable")
        exitProcess(1)
    }
    exitProcess(0)
}
