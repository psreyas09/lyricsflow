"""Resolve Apple Music motion artwork without downloading a video file."""

import json
import logging
import re
from time import monotonic
from unicodedata import normalize
from urllib.parse import urljoin, urlparse

import httpx

LOG = logging.getLogger(__name__)
ORIGIN = "https://music.apple.com"
DEFAULT_ARTWORK_EDGE = 540
ARTWORK_EDGES = (360, DEFAULT_ARTWORK_EDGE, 768, 1080)
CATALOG = "https://amp-api.music.apple.com/v1/catalog/us"
COMMUNITY_INDEX = "https://vivimusicanvas.mkmdevilmi.workers.dev/canvas.json"
COMPILATION = re.compile(r"\b(?:playlist|compilation|essentials|dj mix|today s hits|tour collection)\b")
ARTIST_VIDEOS = ("motionArtistSquare1x1", "motionArtistFullscreen16x9", "motionArtistTall3x4")
ARTIST_PAGE_DATA = re.compile(r'<script\b[^>]*\bid="serialized-server-data"[^>]*>(.*?)</script>', re.DOTALL)
VERSIONS = re.compile(r"\b(?:remix|live|acoustic|instrumental|remastered|demo|sped up|slowed)\b")


def match_text(value):
    return " ".join(re.findall(r"[^\W_]+", normalize("NFKC", value).casefold())) or value.strip()


def match_title(value):
    title = re.sub(r"[\[(]\s*(?:feat\.?|ft\.?|featuring)\s+[^)\]]+[)\]]", "", value,
                   flags=re.IGNORECASE)
    return re.sub(r" bonus track$", "", match_text(title))


def match_release(value):
    return match_text(re.sub(r"\s+-\s+(?:EP|Single)$", "", value, flags=re.IGNORECASE))


def artist_credits(value):
    return {match_text(part) for part in re.split(r"\s*[,&]\s*|\s+(?:feat\.?|ft\.?|and)\s+",
                                                    value, flags=re.IGNORECASE) if part.strip()}


def rank(track, attributes):
    title = match_title(track.title)
    candidate = match_title(attributes.get("name", ""))
    album = match_release(track.album)
    release = match_release(attributes.get("albumName", ""))
    wanted = artist_credits(track.artist)
    credited = artist_credits(attributes.get("artistName", ""))
    if not wanted or not wanted <= credited or COMPILATION.search(release):
        return None
    if not candidate or set(VERSIONS.findall(title)) != set(VERSIONS.findall(candidate)):
        return None
    if candidate == title:
        return 40 + (20 if album and album == release else 0)
    if album and album == release and (f" {title} " in f" {candidate} " or f" {candidate} " in f" {title} "):
        return 35
    return None


class MotionArt:
    def __init__(self, client):
        self.client = client
        self.token = ""
        self.community = []
        self.community_expires = 0

    async def web_token(self):
        page = await self.client.get(f"{ORIGIN}/us/browse", follow_redirects=True)
        page.raise_for_status()
        bundle = re.search(r'<script[^>]+src="(/assets/[^"]+\.js)"', page.text)
        if bundle:
            asset = await self.client.get(ORIGIN + bundle[1])
            asset.raise_for_status()
            token = re.search(r"eyJ[\w-]+\.eyJ[\w-]+\.[\w-]+", asset.text, re.ASCII)
            if token:
                self.token = token[0]
        return self.token

    async def playback_url(self, master, max_edge):
        response = await self.client.get(master)
        response.raise_for_status()
        variants = []
        lines = response.text.splitlines()
        for entry, path in zip(lines, lines[1:]):
            if not entry.startswith("#EXT-X-STREAM-INF:") or "avc1" not in entry:
                continue
            size = re.search(r"RESOLUTION=(\d+)x(\d+)", entry)
            variant = urljoin(master, path.strip())
            if size and urlparse(variant).netloc == "mvod.itunes.apple.com" and variant.startswith("https://"):
                edge = max(map(int, size.groups()))
                bandwidth = re.search(r"(?:^|[:,])BANDWIDTH=(\d+)", entry)
                bitrate = int(bandwidth[1]) if bandwidth else float("inf")
                variants.append((edge > max_edge, abs(edge - max_edge), bitrate, variant))
        return min(variants)[-1] if variants else master

    async def apple_get(self, path, **params):
        for _ in range(2):
            token = self.token or await self.web_token()
            if not token:
                return {}
            response = await self.client.get(f"{CATALOG}/{path}", params=params, headers={
                "Origin": ORIGIN, "Authorization": f"Bearer {token}",
            })
            if response.status_code in (401, 403):
                self.token = ""
                continue
            if response.status_code == 404:
                return {}
            response.raise_for_status()
            return response.json()
        return {}

    async def stream_from(self, attributes, max_edge):
        return await self.stream_from_videos(attributes.get("editorialVideo") or {},
                                             ("motionDetailSquare", "motionSquareVideo1x1",
                                              "motionDetailTall", "motionTallVideo3x4"), max_edge)

    async def stream_from_videos(self, videos, names, max_edge):
        for name in names:
            video = (videos.get(name) or {}).get("video", "")
            parsed = urlparse(video)
            if parsed.scheme == "https" and parsed.hostname == "mvod.itunes.apple.com" and parsed.path.endswith(".m3u8"):
                return await self.playback_url(video, max_edge)
        return ""

    async def find_apple(self, track, max_edge):
        tried_albums = set()
        term = f"{track.artist} {match_title(track.title)}"
        terms = [term]
        if track.album and match_release(track.album) != match_title(track.title):
            terms.insert(0, f"{term} {track.album}")
        for query in terms:
            result = await self.apple_get("search", term=query, types="songs", limit="10",
                                          extend="editorialVideo", include="albums")
            ranked = []
            for song in result.get("results", {}).get("songs", {}).get("data", []):
                attributes = song.get("attributes", {})
                score = rank(track, attributes)
                if score is not None:
                    ranked.append((score, song))
            for _, song in sorted(ranked, key=lambda hit: hit[0], reverse=True):
                attributes = song["attributes"]
                stream = await self.stream_from(attributes, max_edge)
                if stream:
                    return stream
                albums = song.get("relationships", {}).get("albums", {}).get("data", [])
                page = urlparse(attributes.get("url", "")).path
                album_id = albums[0].get("id", "") if albums else page.rsplit("/", 1)[-1] if "/album/" in page else ""
                if not album_id.isdecimal() or album_id in tried_albums:
                    continue
                tried_albums.add(album_id)
                release = await self.apple_get(f"albums/{album_id}", extend="editorialVideo")
                for record in release.get("data", []):
                    stream = await self.stream_from(record.get("attributes", {}), max_edge)
                    if stream:
                        return stream
        return ""

    async def find_community(self, track, max_edge):
        if monotonic() >= self.community_expires:
            self.community_expires = monotonic() + 1800
            response = await self.client.get(COMMUNITY_INDEX)
            response.raise_for_status()
            self.community = response.json().get("items", [])
        for entry in self.community:
            album = entry.get("album") or ""
            if album and track.album and match_release(album) != match_release(track.album):
                continue
            if rank(track, {"name": entry.get("song", ""), "artistName": entry.get("artist", ""),
                            "albumName": album}) is None:
                continue
            url = entry.get("url", "")
            parsed = urlparse(url)
            if parsed.scheme == "https" and parsed.hostname in {
                "files.catbox.moe", "raw.githubusercontent.com", "github.com", "i.scdn.co",
                "canvas-cdn.spotifycdn.com", "mvod.itunes.apple.com", "resources.tidal.com",
            } and parsed.path.endswith((".mp4", ".m3u8")):
                if parsed.hostname == "mvod.itunes.apple.com" and parsed.path.endswith(".m3u8"):
                    return await self.playback_url(url, max_edge)
                return url
        return ""

    async def find_artist(self, track, max_edge):
        # Try the full artist name first so bands with punctuation in their name still match.
        primary = re.split(r"\s+&\s+|,\s+|\s+(?:feat\.?|ft\.?)\s+", track.artist,
                           maxsplit=1, flags=re.IGNORECASE)[0]
        for artist in dict.fromkeys((track.artist, primary)):
            result = await self.apple_get("search", term=artist, types="artists", limit="6")
            artists = result.get("results", {}).get("artists", {}).get("data", [])
            matches = [item for item in artists
                       if match_text(item.get("attributes", {}).get("name", "")) == match_text(artist)]
            if len(matches) != 1:
                continue
            attributes = matches[0]["attributes"]
            artist_url = attributes.get("url", "")
            parsed = urlparse(artist_url)
            if parsed.scheme != "https" or parsed.hostname != "music.apple.com" or "/artist/" not in parsed.path:
                continue
            response = await self.client.get(artist_url, follow_redirects=True)
            response.raise_for_status()
            data = ARTIST_PAGE_DATA.search(response.text)
            if not data:
                continue
            nodes = [json.loads(data[1])]
            while nodes:
                node = nodes.pop()
                if isinstance(node, list):
                    nodes.extend(node)
                elif isinstance(node, dict):
                    # The artist page's header contains videoArtwork separately from album/shelf videos.
                    if "artistLogo" in node:
                        artwork = node.get("videoArtwork") or {}
                        stream = await self.stream_from_videos(artwork.get("dictionary") or {}, ARTIST_VIDEOS, max_edge)
                        if stream:
                            return stream
                    nodes.extend(node.values())
        return ""

    async def find(self, track, max_edge=DEFAULT_ARTWORK_EDGE):
        if not match_title(track.title) or not artist_credits(track.artist):
            return ""
        for lookup in (self.find_apple, self.find_community, self.find_artist):
            try:
                stream = await lookup(track, max_edge)
                if stream:
                    return stream
            except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as exc:
                LOG.debug("Animated artwork lookup failed in %s: %s", lookup.__name__, type(exc).__name__)
        return ""
