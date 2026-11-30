import unittest

import httpx

from lyricflow.mpris.player import Track
from lyricflow.ui.motion_art import MotionArt, match_release, match_title


class MotionArtTests(unittest.IsolatedAsyncioTestCase):
    def test_catalog_labels_match_without_merging_remixes_or_editions(self):
        self.assertEqual(match_title("Closer (feat. Halsey)"), match_title("Closer"))
        self.assertNotEqual(match_title("Closer (feat. Halsey) [R3hab Remix]"), match_title("Closer"))
        self.assertEqual(match_release("Collage - EP"), match_release("Collage"))
        self.assertNotEqual(match_release("Collage (Deluxe)"), match_release("Collage"))

    async def test_single_can_match_an_album_by_song_and_artist(self):
        stream = "https://mvod.itunes.apple.com/artwork.m3u8"
        rendition = "https://mvod.itunes.apple.com/medium.m3u8"
        requested = []

        def respond(request):
            requested.append(request.url.path)
            if request.url.path == "/v1/catalog/us/search":
                if request.url.params["types"] == "artists":
                    return httpx.Response(200, json={"results": {}})
                return httpx.Response(200, json={"results": {"songs": {"data": [
                    {"attributes": {"artistName": "Another artist", "name": "Shape of You",
                                    "url": "https://music.apple.com/us/album/other/1"}},
                    {"attributes": {"artistName": "Ed Sheeran", "name": "Shape of You", "albumName": "÷"},
                     "relationships": {"albums": {"data": [{"id": "2"}]}}},
                ]}}})
            if request.url.path == "/canvas.json":
                return httpx.Response(200, json={"items": []})
            if request.url.path == "/us/browse":
                return httpx.Response(301, headers={"Location": "/us/new"})
            if request.url.path == "/us/new":
                return httpx.Response(200, text='<script src="/assets/app.js"></script>')
            if request.url.path == "/assets/app.js":
                return httpx.Response(200, text='const token = "eyJabc.eyJdef.signature"')
            if request.url.path == "/artwork.m3u8":
                return httpx.Response(200, text=(
                    '#EXTM3U\n#EXT-X-STREAM-INF:RESOLUTION=540x540,BANDWIDTH=600000,CODECS="avc1"\nmedium.m3u8\n'
                    '#EXT-X-STREAM-INF:RESOLUTION=540x540,BANDWIDTH=1000000,CODECS="avc1"\nmedium-higher-bitrate.m3u8\n'
                    '#EXT-X-STREAM-INF:RESOLUTION=360x360,BANDWIDTH=300000,CODECS="avc1"\nsmall.m3u8\n'
                    '#EXT-X-STREAM-INF:RESOLUTION=768x768,BANDWIDTH=1100000,CODECS="avc1"\nhigh.m3u8\n'
                    '#EXT-X-STREAM-INF:RESOLUTION=2160x2160,CODECS="avc1"\nlarge.m3u8\n'
                ))
            self.assertEqual(request.url.path, "/v1/catalog/us/albums/2")
            return httpx.Response(200, json={"data": [{"attributes": {
                "artistName": "Ed Sheeran",
                "editorialVideo": {"motionDetailSquare": {"video": stream}},
            }}]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            provider = MotionArt(client)
            track = Track("Shape of You", "Ed Sheeran", "Shape of You")
            self.assertEqual(await provider.find(track), rendition)
            self.assertEqual(await provider.find(track, 360), "https://mvod.itunes.apple.com/small.m3u8")
            self.assertEqual(await provider.find(track, 768), "https://mvod.itunes.apple.com/high.m3u8")
            self.assertEqual(await provider.find(Track("Shape of You (Live)", "Ed Sheeran", "Other edition")), "")
        self.assertNotIn("/v1/catalog/us/albums/1", requested)

    async def test_community_fallback_matches_the_requested_release(self):
        stream = "https://files.catbox.moe/cover.mp4"

        def respond(request):
            if request.url.path == "/canvas.json":
                return httpx.Response(200, json={"items": [
                    {"song": "Closer", "artist": "The Chainsmokers", "album": "Other",
                     "url": "https://files.catbox.moe/other.mp4"},
                    {"song": "Closer (feat. Halsey)", "artist": "The Chainsmokers", "album": "Collage - EP",
                     "url": stream},
                ]})
            return httpx.Response(503)

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            self.assertEqual(await MotionArt(client).find(Track("Closer", "The Chainsmokers", "Collage")), stream)


    async def test_artist_header_is_a_fallback_for_a_collaboration(self):
        master = "https://mvod.itunes.apple.com/artist.m3u8"
        terms = []

        def respond(request):
            if request.url.path == "/v1/catalog/us/search":
                term = request.url.params["term"]
                if request.url.params["types"] != "artists":
                    return httpx.Response(200, json={})
                terms.append(term)
                artists = [{"attributes": {"name": "The Weeknd",
                                           "url": "https://music.apple.com/us/artist/the-weeknd/5"}}]
                return httpx.Response(200, json={"results": {"artists": {
                    "data": artists if term == "The Weeknd" else [],
                }}})
            if request.url.path == "/canvas.json":
                return httpx.Response(200, json={"items": []})
            if request.url.path == "/us/artist/the-weeknd/5":
                return httpx.Response(200, text=(
                    '<script type="application/json" id="serialized-server-data">'
                    '[{"header":{"artistLogo":null,"videoArtwork":{"dictionary":'
                    '{"motionArtistSquare1x1":{"video":"' + master + '"}}}}}]</script>'
                ))
            self.assertEqual(str(request.url), master)
            return httpx.Response(200, text="#EXTM3U")

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            provider = MotionArt(client)
            provider.token = "test"
            track = Track("Pray For Me", "The Weeknd & Kendrick Lamar", "Pray For Me")
            self.assertEqual(await provider.find(track), master)
        self.assertEqual(terms, ["The Weeknd & Kendrick Lamar", "The Weeknd"])
