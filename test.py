import yt_dlp
import os
import sys
import subprocess
import argparse
import urllib.parse
import urllib.request

class YouTubeDownloader:
    def __init__(self):
        self.progress_hook_callback = None
    
    def set_progress_hook(self, callback):
        """Set the progress hook callback for GUI updates"""
        self.progress_hook_callback = callback
    
    def progress_hook(self, d):
        """Progress hook function to show download progress"""
        if self.progress_hook_callback:
            self.progress_hook_callback(d)
    
    def analyze_video(self, url, extra_opts=None):
        """
        Analyze a video and return available formats
        """
        try:
            # Configure yt-dlp options for analysis only
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'extract_flat': False,
                'nocheckcertificate': True,
                'ignoreerrors': False,
                'socket_timeout': 30,  # 30 second timeout
                'retries': 3,  # Retry up to 3 times
                # Add headers to mimic a real browser
                'http_headers': {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'en-us,en;q=0.5',
                    'Sec-Fetch-Mode': 'navigate',
                },
                'extractor_retries': 3,  # Retry extraction
                'noplaylist': True,
                'playlist_items': '1',
            }

            # Merge any extra options (cookies, headers)
            if extra_opts and isinstance(extra_opts, dict):
                headers_extra = extra_opts.get('http_headers')
                ydl_opts.update({k: v for k, v in extra_opts.items() if k != 'http_headers' and v is not None})
                if headers_extra:
                    base_headers = ydl_opts.get('http_headers', {})
                    base_headers.update(headers_extra)
                    ydl_opts['http_headers'] = base_headers
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                # Extract video info
                info = ydl.extract_info(url, download=False)
                if info:
                    # Get available formats
                    formats = info.get('formats', [])
                    
                    # Filter for video formats with height
                    video_formats = []
                    for fmt in formats:
                        # Check if it's a video format with height
                        if (fmt.get('height') and 
                            fmt.get('height') <= 2160 and  # Up to 4K
                            fmt.get('vcodec') != 'none'):  # Ensure it has video codec
                            
                            # Include formats with or without filesize info
                            ext = fmt.get('ext', '').lower()
                            if ext in ['mp4', 'webm', 'mkv']:
                                video_formats.append(fmt)
                    
                    # If no formats found with filesize, try without filesize requirement
                    if not video_formats:
                        for fmt in formats:
                            if (fmt.get('height') and 
                                fmt.get('height') <= 2160 and 
                                fmt.get('vcodec') != 'none'):
                                
                                ext = fmt.get('ext', '').lower()
                                if ext in ['mp4', 'webm', 'mkv']:
                                    video_formats.append(fmt)
                    
                    # Sort by height (quality) - highest first
                    video_formats.sort(key=lambda x: x.get('height', 0), reverse=True)
                    
                    # If still no formats, return at least some basic formats
                    if not video_formats:
                        # Get any video format with height
                        for fmt in formats:
                            if fmt.get('height') and fmt.get('vcodec') != 'none':
                                video_formats.append(fmt)
                        video_formats.sort(key=lambda x: x.get('height', 0), reverse=True)
                    
                    return info, video_formats
                
                return None, None
                
        except yt_dlp.utils.DownloadError as e:
            error_msg = str(e)
            if "403" in error_msg or "Forbidden" in error_msg:
                print(f"Analysis error (403 Forbidden): {str(e)}")
                print("Possible solutions:")
                print("1. Update yt-dlp: pip install --upgrade yt-dlp")
                print("2. Try again in a few minutes")
                print("3. Check if the video is publicly accessible")
                print("4. Try a different video URL")
            else:
                # Auto-retry with cookies from browsers for gated content
                try:
                    host = urllib.parse.urlparse(url).netloc
                    gated_hosts = ("instagram.com", "redd.it", "reddit.com", "x.com", "twitter.com")
                    if any(h in host for h in gated_hosts):
                        for browser_tuple in [("firefox",), ("chrome",)]:
                            try:
                                retry_opts = dict(ydl_opts)
                                retry_opts['cookiesfrombrowser'] = browser_tuple
                                with yt_dlp.YoutubeDL(retry_opts) as ydl:
                                    info = ydl.extract_info(url, download=False)
                                    if info:
                                        formats = info.get('formats', [])
                                        # Filter and sort similarly
                                        video_formats = []
                                        for fmt in formats:
                                            if (fmt.get('height') and fmt.get('vcodec') != 'none'):
                                                ext = fmt.get('ext', '').lower()
                                                if ext in ['mp4', 'webm', 'mkv']:
                                                    video_formats.append(fmt)
                                        video_formats.sort(key=lambda x: x.get('height', 0), reverse=True)
                                        if not video_formats:
                                            for fmt in formats:
                                                if fmt.get('height') and fmt.get('vcodec') != 'none':
                                                    video_formats.append(fmt)
                                            video_formats.sort(key=lambda x: x.get('height', 0), reverse=True)
                                        return info, video_formats
                            except Exception:
                                continue
                except Exception:
                    pass
                print(f"Download error during analysis: {str(e)}")
            return None, None
        except Exception as e:
            print(f"Error analyzing video: {str(e)}")
            return None, None
    
    def download_video(self, url, download_path, format_index=0, download_type="video", extra_opts=None, format_spec_override=None):
        """
        Download video with specified format
        """
        try:
            # Create download path if it doesn't exist
            if not os.path.exists(download_path):
                os.makedirs(download_path)
            
            # Select format based on download type and index
            # Optimization: if format_index == 0, skip pre-analysis to avoid failures on gated pages
            formats = None
            if download_type == "audio":
                if format_index == 0:
                    format_spec = 'bestaudio/best'
                else:
                    video_info, formats = self.analyze_video(url, extra_opts=extra_opts)
                    if not formats:
                        return False, "Could not analyze video formats"
                    audio_formats = [fmt for fmt in formats if fmt.get('acodec', 'none') != 'none']
                    if format_index <= len(audio_formats):
                        selected_format = audio_formats[format_index - 1]
                        format_id = selected_format.get('format_id')
                        format_spec = str(format_id)
                    else:
                        return False, "Invalid audio format index"
            else:
                if format_index == 0:
                    # Best quality up to 4K
                    format_spec = 'bestvideo[height<=2160][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=2160]+bestaudio/best[height<=2160]/best'
                else:
                    video_info, formats = self.analyze_video(url, extra_opts=extra_opts)
                    if not formats:
                        return False, "Could not analyze video formats"
                    if format_index <= len(formats):
                        selected_format = formats[format_index - 1]
                        format_id = selected_format.get('format_id')
                        format_spec = f'{format_id}+bestaudio[ext=m4a]/bestaudio'
                    else:
                        return False, "Invalid format index"

            if format_spec_override:
                format_spec = format_spec_override
            
            # Configure yt-dlp options for download
            ydl_opts = {
                'format': format_spec,
                'outtmpl': os.path.join(download_path, '%(title)s.%(ext)s'),
                'progress_hooks': [self.progress_hook],
                'ignoreerrors': False,
                'no_warnings': False,
                'verbose': False,
                'nocheckcertificate': True,
                # Add headers to mimic a real browser
                'http_headers': {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'en-us,en;q=0.5',
                    'Sec-Fetch-Mode': 'navigate',
                },
                'socket_timeout': 30,
                'retries': 3,
                'extractor_retries': 3,  # Retry extraction
                'noplaylist': True,
            }
            
            # Add audio-specific options
            if download_type == "audio":
                ydl_opts.update({
                    'postprocessors': [
                        {
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': 'mp3',
                        'preferredquality': '192',
                        }
                    ],
                    'writesubtitles': False,
                    'writeautomaticsub': False,
                })
            else:
                # Video-specific options
                ydl_opts.update({
                    'merge_output_format': 'mp4',
                    'writesubtitles': False,
                    'writeautomaticsub': False,
                })

            # Merge extra options (cookies, cookiesfrombrowser, user-agent overrides, etc.)
            if extra_opts and isinstance(extra_opts, dict):
                # Merge http_headers specially to avoid overwriting defaults
                headers_extra = extra_opts.pop('http_headers', None)
                ydl_opts.update({k: v for k, v in extra_opts.items() if v is not None})
                if headers_extra:
                    base_headers = ydl_opts.get('http_headers', {})
                    base_headers.update(headers_extra)
                    ydl_opts['http_headers'] = base_headers

            # If Referer not provided, set it to the page URL to help sites like Reddit/i.redd.it
            headers = ydl_opts.get('http_headers', {})
            if 'Referer' not in headers:
                headers['Referer'] = url
            ydl_opts['http_headers'] = headers
            
            # Download the video
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            
            return True, download_path
            
        except yt_dlp.utils.DownloadError as e:
            error_msg = str(e)
            # Auto-retry with browser cookies for gated domains (no flags needed)
            try:
                gated_hosts = ("instagram.com", "redd.it", "reddit.com", "x.com", "twitter.com")
                host = urllib.parse.urlparse(url).netloc
                if any(h in host for h in gated_hosts):
                    for browser_tuple in [("firefox",), ("chrome",)]:
                        try:
                            retry_opts = dict(ydl_opts)
                            # Remove 'quiet'/'verbose' if present from analyze opts; keep download opts
                            retry_opts['cookiesfrombrowser'] = browser_tuple
                            with yt_dlp.YoutubeDL(retry_opts) as ydl:
                                ydl.download([url])
                            return True, download_path
                        except Exception:
                            continue
            except Exception:
                pass
            # Fallback for direct i.redd.it image/gif/mp4 links that yt-dlp may reject via media wrapper
            try:
                parsed = urllib.parse.urlparse(url)
                if ('Unsupported URL' in error_msg and parsed.netloc.endswith('i.redd.it')):
                    filename = os.path.basename(parsed.path) or 'downloaded_file'
                    out_dir = download_path
                    if not os.path.exists(out_dir):
                        os.makedirs(out_dir)
                    out_file = os.path.join(out_dir, filename)
                    req = urllib.request.Request(url, headers=ydl_opts.get('http_headers', {}))
                    with urllib.request.urlopen(req, timeout=30) as resp, open(out_file, 'wb') as f:
                        f.write(resp.read())
                    return True, out_dir
            except Exception:
                pass
            if "403" in error_msg or "Forbidden" in error_msg:
                error_msg = f"Download error (403 Forbidden): {str(e)}\n\nPossible solutions:\n1. Update yt-dlp: pip install --upgrade yt-dlp\n2. Try again in a few minutes\n3. Check if the video is publicly accessible\n4. Try a different video URL"
            else:
                error_msg = f"Download error: {str(e)}"
            return False, error_msg
            
        except Exception as e:
            error_msg = f"Error occurred: {str(e)}"
            return False, error_msg
    
    def handle_gui_callback(self, action, url, download_path, format_index, download_type="video"):
        """
        Handle callbacks from the GUI
        """
        if action == 'analyze':
            return self.analyze_video(url)
        elif action == 'download':
            return self.download_video(url, download_path, format_index, download_type)
        else:
            return False, "Unknown action"


def _console_progress_hook(d):
    status = d.get('status')
    if status == 'downloading':
        total_bytes = d.get('total_bytes') or d.get('total_bytes_estimate')
        downloaded = d.get('downloaded_bytes', 0)
        percent = (downloaded / total_bytes * 100) if total_bytes else 0
        speed = d.get('speed')
        eta = d.get('eta')
        line = f"\rDownloading: {percent:5.1f}%"
        if speed:
            line += f" | Speed: {speed/1024/1024:5.2f} MB/s"
        if eta:
            line += f" | ETA: {eta:>4}s"
        sys.stdout.write(line)
        sys.stdout.flush()
    elif status == 'finished':
        sys.stdout.write("\nMerging/processing...\n")
        sys.stdout.flush()

def format_duration(seconds):
    """
    Format duration from seconds to readable format
    """
    if not seconds:
        return "Unknown"
    
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    
    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    elif minutes > 0:
        return f"{minutes}m {secs}s"
    else:
        return f"{secs}s"

def show_quality_info():
    """
    Show information about available quality options
    """
    print("QUALITY OPTIONS:")
    print("=" * 30)
    print("• 4K (2160p) - Ultra HD")
    print("• 2K (1440p) - QHD")
    print("• 1080p - Full HD")
    print("• 720p - HD")
    print("• 480p - SD")
    print("• 360p - Low quality")
    print("• 240p - Very low quality")
    print("• 144p - Minimum quality")
    print("\nThe tool will pick the best matching format available.")

def _build_format_spec(quality, audio_only):
    if audio_only:
        return 'bestaudio/best'
    if not quality:
        return None
    quality = str(quality).lower()
    quality_to_height = {
        '2160p': 2160, '4k': 2160,
        '1440p': 1440, '2k': 1440,
        '1080p': 1080, 'fhd': 1080,
        '720p': 720, 'hd': 720,
        '480p': 480, 'sd': 480,
        '360p': 360,
        '240p': 240,
        '144p': 144,
    }
    height = quality_to_height.get(quality)
    if height is None and quality.isdigit():
        height = int(quality)
    if height is None:
        return None
    return (
        f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/"
        f"bestvideo[height<={height}]+bestaudio/"
        f"best[height<={height}]/best"
    )


def _normalize_url(url: str) -> str:
    """Unwraps certain redirector URLs (e.g., reddit /media?url=...)."""
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.netloc.endswith('reddit.com') and parsed.path == '/media':
            qs = urllib.parse.parse_qs(parsed.query)
            raw = qs.get('url', [None])[0]
            if raw:
                return urllib.parse.unquote(raw)
        return url
    except Exception:
        return url


def _prompt_select_video_format(info, formats):
    # Build unique choices by height and ext
    choices = []
    seen = set()
    for f in sorted(formats, key=lambda x: (x.get('height', 0), x.get('ext', '')), reverse=True):
        height = f.get('height')
        vcodec = f.get('vcodec')
        if not height or vcodec == 'none':
            continue
        ext = f.get('ext') or ''
        key = (height, ext)
        if key in seen:
            continue
        seen.add(key)
        fps = f.get('fps')
        size = f.get('filesize') or f.get('filesize_approx')
        size_mb = f" ~{int(size/1024/1024)}MB" if size else ''
        label = f"{height}p {ext}{' ' + str(int(fps)) + 'fps' if fps else ''}{size_mb}"
        choices.append((label, f))

    if not choices:
        return None

    print("Available resolutions:")
    print("0) Best available (auto)")
    for idx, (label, _) in enumerate(choices, start=1):
        print(f"{idx}) {label}")
    while True:
        sel = input("Choose option [0..{}]: ".format(len(choices))).strip() or '0'
        if sel.isdigit():
            sel = int(sel)
            if 0 <= sel <= len(choices):
                break
        print("Invalid selection.")
    if sel == 0:
        return None
    selected = choices[sel - 1][1]
    fmt_id = selected.get('format_id')
    # Build format spec combining video format with best audio
    return f"{fmt_id}+bestaudio[ext=m4a]/bestaudio"


def main():
    """
    If URLs are provided, run as CLI (no GUI). Otherwise, start GUI.
    """
    # If user provided any non-script arguments, treat as CLI mode
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('urls', nargs='*')
    known, _ = parser.parse_known_args()

    if len(known.urls) > 0:
        # Full CLI with options
        cli = argparse.ArgumentParser(
            description='Download videos or audio from many sites using yt-dlp.'
        )
        cli.add_argument('urls', nargs='+', help='One or more video page URLs')
        cli.add_argument('-o', '--output', default=os.path.join(os.getcwd(), 'downloads'),
                         help='Output directory (default: ./downloads)')
        cli.add_argument('-q', '--quality', default=None,
                         help='Desired quality (e.g., 2160p, 1080p, 720p). Default: best')
        cli.add_argument('-a', '--audio', action='store_true', help='Download audio only (mp3)')
        cli.add_argument('--format', dest='format_spec', default=None,
                         help='Advanced yt-dlp format selector to override defaults')
        cli.add_argument('--choose', action='store_true', help='Prompt to choose available resolution(s)')
        cli.add_argument('--name-template', dest='name_template', default='%(title)s [%(id)s].%(ext)s',
                         help='Filename template (default: %%(title)s [%%(id)s].%%(ext)s)')
        overwrite_group = cli.add_mutually_exclusive_group()
        overwrite_group.add_argument('--overwrite', dest='overwrite', action='store_true', default=True,
                                     help='Overwrite existing files (default)')
        overwrite_group.add_argument('--no-overwrite', dest='overwrite', action='store_false',
                                     help='Do not overwrite existing files')
        cli.add_argument('--cookies', dest='cookiefile', default=None,
                         help='Path to a cookies.txt file (Netscape format) for authenticated/age-gated content')
        cli.add_argument('--cookies-from-browser', dest='cookies_from_browser', default=None,
                         help='Load cookies from browser (e.g., firefox or chrome). Optionally append :PROFILE (e.g., firefox:default)')
        args = cli.parse_args()

        print('ANY VIDEO DOWNLOADER (yt-dlp)')
        print('=' * 40)
        show_quality_info()
        print('\n' + '=' * 40)

        downloader = YouTubeDownloader()
        downloader.set_progress_hook(_console_progress_hook)

        format_spec = args.format_spec or _build_format_spec(args.quality, args.audio)

        # Build extra yt-dlp options
        extra_opts = {
            'overwrites': args.overwrite,
            'outtmpl': os.path.join(args.output, args.name_template),
        }
        if args.cookiefile:
            extra_opts['cookiefile'] = args.cookiefile
        if args.cookies_from_browser:
            # Parse value like "firefox" or "firefox:default"
            parts = args.cookies_from_browser.split(':', 1)
            browser = parts[0]
            if len(parts) == 2 and parts[1]:
                extra_opts['cookiesfrombrowser'] = (browser, parts[1])
            else:
                extra_opts['cookiesfrombrowser'] = (browser,)
        overall_success = True
        for url in args.urls:
            original_url = url
            url = _normalize_url(url)
            print(f"\nProcessing: {url}")
            # Optionally prompt for format (only when --choose is provided)
            format_override = None
            if (args.format_spec is None and args.quality is None) and args.choose and not args.audio:
                info, fmts = downloader.analyze_video(url, extra_opts=extra_opts)
                if fmts:
                    format_override = _prompt_select_video_format(info, fmts)
            success, msg = downloader.download_video(
                url=url,
                download_path=args.output,
                format_index=0,
                download_type='audio' if args.audio else 'video',
                extra_opts=extra_opts,
                format_spec_override=args.format_spec or format_override or _build_format_spec(args.quality, args.audio),
            )
            if success:
                print(f"✔ Saved to: {msg}")
            else:
                overall_success = False
                print(f"✖ Failed: {msg}")

        sys.exit(0 if overall_success else 1)

    # Interactive console mode (no URLs passed)
    cli = argparse.ArgumentParser(
        description='Download videos or audio from many sites using yt-dlp.'
    )
    cli.add_argument('-o', '--output', default=os.path.join(os.getcwd(), 'downloads'),
                     help='Output directory (default: ./downloads)')
    cli.add_argument('-q', '--quality', default=None,
                     help='Desired quality (e.g., 2160p, 1080p, 720p). Default: best')
    cli.add_argument('-a', '--audio', action='store_true', help='Download audio only (mp3)')
    cli.add_argument('--format', dest='format_spec', default=None,
                     help='Advanced yt-dlp format selector to override defaults')
    cli.add_argument('--choose', action='store_true', help='Prompt to choose available resolution(s)')
    cli.add_argument('--name-template', dest='name_template', default='%(title)s [%(id)s].%(ext)s',
                     help='Filename template (default: %%(title)s [%%(id)s].%%(ext)s)')
    overwrite_group = cli.add_mutually_exclusive_group()
    overwrite_group.add_argument('--overwrite', dest='overwrite', action='store_true', default=True,
                                 help='Overwrite existing files (default)')
    overwrite_group.add_argument('--no-overwrite', dest='overwrite', action='store_false',
                                 help='Do not overwrite existing files')
    cli.add_argument('--cookies', dest='cookiefile', default=None,
                     help='Path to a cookies.txt file (Netscape format) for authenticated/age-gated content')
    cli.add_argument('--cookies-from-browser', dest='cookies_from_browser', default=None,
                     help='Load cookies from browser (e.g., firefox or chrome). Optionally append :PROFILE (e.g., firefox:default)')
    args = cli.parse_args([])

    print('ANY VIDEO DOWNLOADER (yt-dlp) — Interactive mode')
    print('=' * 40)
    show_quality_info()
    print('\n' + '=' * 40)
    
    downloader = YouTubeDownloader()
    downloader.set_progress_hook(_console_progress_hook)

    format_spec = args.format_spec or _build_format_spec(args.quality, args.audio)

    # Build extra yt-dlp options
    extra_opts = {
        'overwrites': args.overwrite,
        'outtmpl': os.path.join(args.output, args.name_template),
    }
    if args.cookiefile:
        extra_opts['cookiefile'] = args.cookiefile
    if args.cookies_from_browser:
        parts = args.cookies_from_browser.split(':', 1)
        browser = parts[0]
        if len(parts) == 2 and parts[1]:
            extra_opts['cookiesfrombrowser'] = (browser, parts[1])
        else:
            extra_opts['cookiesfrombrowser'] = (browser,)

    print('Paste a URL (or empty line to quit). You can paste multiple times:')
    while True:
        try:
            original_url = input('URL> ').strip()
        except EOFError:
            break
        if not original_url:
            break
        url = _normalize_url(original_url)
        print(f"\nProcessing: {url}")
        # Optionally prompt format when --choose is provided
        format_override = None
        if (args.format_spec is None and args.quality is None) and args.choose and not args.audio:
            info, fmts = downloader.analyze_video(url, extra_opts=extra_opts)
            if fmts:
                format_override = _prompt_select_video_format(info, fmts)
        success, msg = downloader.download_video(
            url=url,
            download_path=args.output,
            format_index=0,
            download_type='audio' if args.audio else 'video',
            extra_opts=extra_opts,
            format_spec_override=args.format_spec or format_override or _build_format_spec(args.quality, args.audio),
        )
        if success:
            print(f"✔ Saved to: {msg}")
        else:
            print(f"✖ Failed: {msg}")

if __name__ == "__main__":
    main()

