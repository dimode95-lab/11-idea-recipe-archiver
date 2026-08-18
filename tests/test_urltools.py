from app.urltools import classify_url, extract_video_id, video_url


def test_video_urls():
    assert classify_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "video"
    assert classify_url("https://youtu.be/dQw4w9WgXcQ") == "video"
    assert classify_url("https://m.youtube.com/watch?v=dQw4w9WgXcQ&t=10") == "video"
    assert classify_url("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "video"

def test_playlist_urls():
    assert classify_url("https://www.youtube.com/playlist?list=PLabc") == "playlist"
    assert classify_url("https://www.youtube.com/watch?list=PLabc") == "playlist"

def test_channel_urls():
    assert classify_url("https://www.youtube.com/@paikscuisine") == "channel"
    assert classify_url("https://www.youtube.com/channel/UCabc123") == "channel"
    assert classify_url("https://www.youtube.com/c/somechannel/videos") == "channel"

def test_invalid_urls():
    assert classify_url("") == "invalid"
    assert classify_url("https://vimeo.com/12345") == "invalid"
    assert classify_url("not a url at all") == "invalid"
    assert classify_url("https://www.youtube.com/watch?v=short") == "invalid"

def test_extract_video_id_and_ts_link():
    assert extract_video_id("https://youtu.be/dQw4w9WgXcQ?t=5") == "dQw4w9WgXcQ"
    assert extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert video_url("dQw4w9WgXcQ", 135) == "https://youtu.be/dQw4w9WgXcQ?t=135"
