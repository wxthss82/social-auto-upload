#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import argparse
import asyncio
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sau_cli import resolve_account_file
from uploader.douyin_uploader.main import DouYinNote, cookie_auth as douyin_cookie_auth
from uploader.ks_uploader.main import KSNote, cookie_auth as kuaishou_cookie_auth
from uploader.xiaohongshu_uploader.main import XiaoHongShuNote, cookie_auth as xiaohongshu_cookie_auth

def export_photos(album_name: str, dest_dir: str) -> list[str]:
    """
    Sequentially exports photos from the specified macOS Photos app album.
    Renames them sequentially to avoid name collisions and maintain sorting.
    """
    os.makedirs(dest_dir, exist_ok=True)
    temp_dir = os.path.join(dest_dir, "temp")
    os.makedirs(temp_dir, exist_ok=True)
    
    # Get total count of media items in the album
    count_script = f'tell application "Photos" to get count of media items of album "{album_name}"'
    res = subprocess.run(['osascript', '-e', count_script], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Failed to query album '{album_name}': {res.stderr.strip()}")
    
    total_count = int(res.stdout.strip())
    print(f"Found {total_count} media items in Photos album '{album_name}'")
    
    exported_files = []
    for idx in range(1, total_count + 1):
        # Clear temp directory
        for f in os.listdir(temp_dir):
            file_path = os.path.join(temp_dir, f)
            if os.path.isfile(file_path):
                os.remove(file_path)
            elif os.path.isdir(file_path):
                shutil.rmtree(file_path)
                
        # Export a single photo to the temp directory
        export_script = f'''
        tell application "Photos"
            set targetAlbum to album "{album_name}"
            set photoList to media items of targetAlbum
            set aPhoto to item {idx} of photoList
            set exportFolder to POSIX file "{temp_dir}" as alias
            export {{aPhoto}} to exportFolder using originals true
        end tell
        '''
        print(f"[{idx}/{total_count}] Exporting photo from Photos app...")
        res = subprocess.run(['osascript', '-e', export_script], capture_output=True, text=True)
        if res.returncode != 0:
            print(f"Error exporting photo index {idx}: {res.stderr.strip()}")
            continue
            
        files = os.listdir(temp_dir)
        if not files:
            print(f"Warning: No file found in temp directory for photo index {idx}")
            continue
            
        file = files[0]
        ext = os.path.splitext(file)[1]
        new_filename = f"photo_{idx:03d}{ext.lower()}"
        dest_path = os.path.join(dest_dir, new_filename)
        shutil.move(os.path.join(temp_dir, file), dest_path)
        exported_files.append(dest_path)
        
    shutil.rmtree(temp_dir, ignore_errors=True)
    return sorted(exported_files)

async def check_cookies(platforms: list[str], account: str):
    """
    Pre-flight checks to ensure cookie files are present and active.
    """
    print("\n--- Pre-flight Cookie Validation ---")
    if "xiaohongshu" in platforms:
        xhs_cookie = resolve_account_file("xiaohongshu", account)
        if not xhs_cookie.exists():
            raise FileNotFoundError(f"Xiaohongshu cookie file missing: {xhs_cookie}")
        if not await xiaohongshu_cookie_auth(str(xhs_cookie)):
            raise RuntimeError(f"Xiaohongshu cookie is invalid or expired: {xhs_cookie}")
        print("✅ Xiaohongshu cookie is active.")
        
    if "douyin" in platforms:
        dy_cookie = resolve_account_file("douyin", account)
        if not dy_cookie.exists():
            raise FileNotFoundError(f"Douyin cookie file missing: {dy_cookie}")
        if not await douyin_cookie_auth(str(dy_cookie)):
            raise RuntimeError(f"Douyin cookie is invalid or expired: {dy_cookie}")
        print("✅ Douyin cookie is active.")
        
    if "kuaishou" in platforms:
        ks_cookie = resolve_account_file("kuaishou", account)
        if not ks_cookie.exists():
            raise FileNotFoundError(f"Kuaishou cookie file missing: {ks_cookie}")
        if not await kuaishou_cookie_auth(str(ks_cookie)):
            raise RuntimeError(f"Kuaishou cookie is invalid or expired: {ks_cookie}")
        print("✅ Kuaishou cookie is active.")
    print("------------------------------------\n")

async def upload_batch(image_paths: list[str], idx: int, total_groups: int, args):
    """
    Uploads a single batch of images to the configured social platforms.
    """
    title = f"画作分享 ({idx}/{total_groups})"
    note = f"相册“导入项目19:00”的照片分享，第{idx}组。喜欢的朋友点赞关注！"
    tags = ['插画', '动漫', '同人']
    
    xhs_cookie = resolve_account_file("xiaohongshu", args.account)
    douyin_cookie = resolve_account_file("douyin", args.account)
    ks_cookie = resolve_account_file("kuaishou", args.account)
    
    print(f"\n==========================================")
    print(f"Uploading Batch {idx}/{total_groups} ({len(image_paths)} images)")
    print(f"Title: {title}")
    print(f"==========================================\n")
    
    # 1. Xiaohongshu Note Upload
    if "xiaohongshu" in args.platforms:
        print("-> Uploading to Xiaohongshu...")
        try:
            xhs_note = XiaoHongShuNote(
                image_paths=image_paths,
                note=note,
                tags=tags,
                publish_date=0,
                account_file=str(xhs_cookie),
                title=title,
                publish_strategy="immediate",
                debug=args.debug,
                headless=args.headless,
            )
            await xhs_note.main()
            print("🎉 Xiaohongshu upload complete!")
        except Exception as e:
            print(f"❌ Xiaohongshu upload FAILED: {e}")
            if not args.ignore_errors:
                raise
        await asyncio.sleep(args.interval)
        
    # 2. Douyin Note Upload
    if "douyin" in args.platforms:
        print("-> Uploading to Douyin...")
        try:
            dy_note = DouYinNote(
                image_paths=image_paths,
                note=note,
                tags=tags,
                publish_date=0,
                account_file=str(douyin_cookie),
                title=title,
                publish_strategy="immediate",
                debug=args.debug,
                headless=args.headless,
            )
            await dy_note.douyin_upload_note()
            print("🎉 Douyin upload complete!")
        except Exception as e:
            print(f"❌ Douyin upload FAILED: {e}")
            if not args.ignore_errors:
                raise
        await asyncio.sleep(args.interval)
        
    # 3. Kuaishou Note Upload
    if "kuaishou" in args.platforms:
        print("-> Uploading to Kuaishou...")
        try:
            ks_note = KSNote(
                image_paths=image_paths,
                note=note,
                tags=tags,
                publish_date=0,
                account_file=str(ks_cookie),
                title=title,
                publish_strategy="immediate",
                debug=args.debug,
                headless=args.headless,
            )
            await ks_note.main()
            print("🎉 Kuaishou upload complete!")
        except Exception as e:
            print(f"❌ Kuaishou upload FAILED: {e}")
            if not args.ignore_errors:
                raise
        await asyncio.sleep(args.interval)

async def main():
    parser = argparse.ArgumentParser(description="Batch publish photos to Xiaohongshu, Douyin, and Kuaishou.")
    parser.add_argument("--account", type=str, default="wxthss82", help="Account name suffix (e.g. wxthss82)")
    parser.add_argument("--album", type=str, default="导入项目19:00", help="Photos app album name")
    parser.add_argument("--platforms", type=str, default="xiaohongshu,douyin,kuaishou", help="Comma-separated list of target platforms")
    parser.add_argument("--dry-run", action="store_true", help="Perform pre-flight and export files only, do not upload")
    parser.add_argument("--force-export", action="store_true", help="Force re-export photos even if 335 items exist in media/export_1900")
    parser.add_argument("--interval", type=int, default=15, help="Interval (seconds) between platform uploads inside a batch")
    parser.add_argument("--group-delay", type=int, default=60, help="Delay (seconds) between batches to mitigate spam risk")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of batches to upload (useful for testing)")
    parser.add_argument("--start-batch", type=int, default=1, help="Start uploading from this batch number (1-indexed)")
    parser.add_argument("--ignore-errors", action="store_true", help="Continue uploading remaining batches even if one fails")
    parser.add_argument("--headless", action="store_true", help="Run Playwright in headless mode")
    parser.add_argument("--debug", action="store_true", help="Enable uploader debug logging and screenshots")
    parser.add_argument("--cleanup", action="store_true", help="Clean up exported photos on disk after successful run")
    
    args = parser.parse_args()
    args.platforms = [p.strip().lower() for p in args.platforms.split(",") if p.strip()]
    
    # 1. Pre-flight check
    if not args.dry_run:
        await check_cookies(args.platforms, args.account)
        
    # 2. Export / Reuse Photos
    dest_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "media", "export_1900")
    
    existing_files = []
    if os.path.exists(dest_dir) and not args.force_export:
        existing_files = sorted([
            os.path.join(dest_dir, f) for f in os.listdir(dest_dir)
            if f.startswith("photo_") and os.path.isfile(os.path.join(dest_dir, f))
        ])
        
    if len(existing_files) == 335:
        print(f"Found exactly 335 files in '{dest_dir}'. Reusing them.")
        exported_files = existing_files
    else:
        print(f"Exporting files to '{dest_dir}'...")
        exported_files = export_photos(args.album, dest_dir)
        
    # 3. Batch splitting
    batch_size = 18
    batches = [exported_files[i:i + batch_size] for i in range(0, len(exported_files), batch_size)]
    total_groups = len(batches)
    print(f"Split {len(exported_files)} photos into {total_groups} batches of up to {batch_size} photos each.")
    
    if args.dry_run:
        print("\n--- Dry Run Completed Successfully! ---")
        print(f"Total Batches: {total_groups}")
        for idx, batch in enumerate(batches, 1):
            print(f"  Batch {idx}: {len(batch)} photos (Starts with {os.path.basename(batch[0])})")
        print("----------------------------------------\n")
        return
        
    # 4. Sequential Uploading
    upload_limit = args.limit if args.limit is not None else total_groups
    start_idx = args.start_batch - 1
    target_batches = batches[start_idx : start_idx + upload_limit]
    
    first_run = True
    for idx_offset, batch in enumerate(target_batches):
        idx = args.start_batch + idx_offset
        if not first_run:
            print(f"Waiting {args.group_delay} seconds before starting the next batch to reduce platform spam flags...")
            await asyncio.sleep(args.group_delay)
        first_run = False
        
        await upload_batch(batch, idx, total_groups, args)
        
    # 5. Cleanup
    if args.cleanup:
        print(f"Cleaning up export folder: {dest_dir}")
        shutil.rmtree(dest_dir, ignore_errors=True)
        
    print("\n🎉 All batch publishing operations completed!")

if __name__ == "__main__":
    asyncio.run(main())
