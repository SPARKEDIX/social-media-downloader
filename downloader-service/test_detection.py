"""Test platform detection for all supported platforms."""
import sys
sys.path.insert(0, '.')

from app import extract_platform

# Format: (display_name, expected_detection, [urls])
TEST_URLS = [
    ("YouTube", "youtube", [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtu.be/yvOh7vVqlaE",
        "https://www.youtube.com/shorts/abc123",
    ]),
    ("TikTok", "tiktok", [
        "https://www.tiktok.com/@user/video/1234567890",
        "https://vm.tiktok.com/ZMJabc123/",
    ]),
    ("Instagram", "instagram", [
        "https://www.instagram.com/p/ABC123xyz/",
        "https://www.instagram.com/reel/XYZ789/",
        "https://www.instagram.com/tv/ABC123/",
    ]),
    ("Facebook", "facebook", [
        "https://www.facebook.com/user/videos/12345/",
        "https://fb.watch/abc123xyz/",
    ]),
    ("Twitter/X", "twitter", [
        "https://twitter.com/user/status/1234567890",
        "https://x.com/user/status/1234567890",
    ]),
    ("Vimeo", "vimeo", [
        "https://vimeo.com/123456789",
    ]),
    ("Dailymotion", "dailymotion", [
        "https://www.dailymotion.com/video/x123456",
    ]),
    ("Pinterest", "pinterest", [
        "https://www.pinterest.com/pin/123456789/",
    ]),
    ("Reddit", "reddit", [
        "https://www.reddit.com/r/videos/comments/abc123/",
    ]),
    ("Twitch", "twitch", [
        "https://www.twitch.tv/user/clip/abc123",
    ]),
    ("LinkedIn", "linkedin", [
        "https://www.linkedin.com/posts/user_abc123",
    ]),
    ("Snapchat", "snapchat", [
        "https://www.snapchat.com/spotlight/abc123",
    ]),
    ("Threads", "threads", [
        "https://threads.net/@user/post/abc123",
    ]),
    ("Telegram", "telegram", [
        "https://t.me/s/channelname/123",
        "https://t.me/channelname",
        "https://web.telegram.org/k/#channelname",
    ]),
    ("Generic (unknown)", "generic", [
        "https://example.com/some-page",
        "https://unknown-site.com/video/123",
    ]),
]

def run_tests():
    print("=" * 70)
    print("Platform Detection Test — Snedle Downloader Service")
    print("=" * 70)

    all_passed = True
    for display_name, expected, urls in TEST_URLS:
        for url in urls:
            detected = extract_platform(url)
            status = "PASS" if detected == expected else "FAIL"
            if detected != expected:
                all_passed = False
            print(f"{status:8} | {display_name:18} | {url}")
            print(f"{'':8}   Expected: {expected:12} | Detected: {detected}")

    print("=" * 70)
    if all_passed:
        print("ALL platform detection tests PASSED!")
    else:
        print("Some tests FAILED — check detection logic")
    print("=" * 70)

if __name__ == "__main__":
    run_tests()
