"""30-second Google clips cut from an approved reel with AWS Elemental MediaConvert.

The editor's master is never changed. MediaConvert writes two files into 7-google/:
  {date}-{product}-google.mp4         720x1280, H.264, starts playing instantly (~10-20 MB)
  {date}-{product}-cover.0000000.jpg  first frame of the clip, used as the Google Update photo
The tick polls the job and marks the clip ready.
"""
import os

import boto3

from .util import iso, now_ist, today_ist

CLIP_SECONDS = 30
FOLDER = "7-google/"
_mc = None


def mc():
    global _mc
    if _mc is None:
        _mc = boto3.client("mediaconvert")
    return _mc


def _tc(seconds):
    s = max(0, int(seconds))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}:00"


def base_name(r):
    from . import captions, social
    name = captions.product_name(r) or r.get("slug") or r["id"]
    return f"{today_ist().isoformat()}-{social.slugify(name)[:60]}"


def job_settings(bucket, src_key, dest_base, start, end=None):
    """MediaConvert job: clip [start, start+30s), one MP4 and one cover JPEG. Basic-tier features only."""
    dest = f"s3://{bucket}/{FOLDER}{dest_base}"
    return {
        "TimecodeConfig": {"Source": "ZEROBASED"},
        "Inputs": [{
            "FileInput": f"s3://{bucket}/{src_key}",
            "TimecodeSource": "ZEROBASED",
            "InputClippings": [{"StartTimecode": _tc(start), "EndTimecode": _tc(end if end else start + CLIP_SECONDS)}],
            "AudioSelectors": {"Audio Selector 1": {"DefaultSelection": "DEFAULT"}},
            "VideoSelector": {"Rotate": "AUTO"},
        }],
        "OutputGroups": [
            {
                "Name": "google-clip",
                "OutputGroupSettings": {"Type": "FILE_GROUP_SETTINGS", "FileGroupSettings": {"Destination": dest}},
                "Outputs": [{
                    "NameModifier": "-google",
                    "ContainerSettings": {"Container": "MP4", "Mp4Settings": {"MoovPlacement": "PROGRESSIVE_DOWNLOAD"}},
                    "VideoDescription": {
                        "Width": 720, "Height": 1280, "ScalingBehavior": "FIT",
                        "CodecSettings": {"Codec": "H_264", "H264Settings": {
                            "RateControlMode": "VBR", "Bitrate": 3000000, "MaxBitrate": 4500000,
                            "QualityTuningLevel": "SINGLE_PASS", "CodecProfile": "HIGH", "CodecLevel": "AUTO",
                            "GopSize": 2, "GopSizeUnits": "SECONDS", "SceneChangeDetect": "ENABLED"}},
                    },
                    "AudioDescriptions": [{
                        "AudioSourceName": "Audio Selector 1",
                        "CodecSettings": {"Codec": "AAC", "AacSettings": {
                            "Bitrate": 128000, "CodingMode": "CODING_MODE_2_0", "SampleRate": 48000}},
                    }],
                }],
            },
            {
                "Name": "google-cover",
                "OutputGroupSettings": {"Type": "FILE_GROUP_SETTINGS", "FileGroupSettings": {"Destination": dest}},
                "Outputs": [{
                    "NameModifier": "-cover",
                    "ContainerSettings": {"Container": "RAW"},
                    "VideoDescription": {
                        "Width": 720, "Height": 1280, "ScalingBehavior": "FIT",
                        "CodecSettings": {"Codec": "FRAME_CAPTURE", "FrameCaptureSettings": {
                            "FramerateNumerator": 1, "FramerateDenominator": 1, "MaxCaptures": CLIP_SECONDS, "Quality": 85}},
                    },
                }],
            },
        ],
    }


def start(r, bucket=None, start_at=None):
    """Kick off (or redo) the Google clip for a reel. Returns the new googleClip record."""
    bucket = bucket or os.environ["MEDIA_BUCKET"]
    s = max(0, int(start_at if start_at is not None else (r.get("googleStart") or 0)))
    dur = float(r.get("durationSec") or 0)
    if dur and s + CLIP_SECONDS > dur:          # short reel or window past the end: keep inside the video
        s = max(0, int(dur - CLIP_SECONDS))
    e = int(min(s + CLIP_SECONDS, dur)) if dur else s + CLIP_SECONDS
    dest = base_name(r)
    from .social import cover_ms
    idx = int(min(max(round(cover_ms(r) / 1000 - s), 0), max(e - s - 1, 0)))
    job = mc().create_job(Role=os.environ["MC_ROLE"], Settings=job_settings(bucket, r["videoKey"], dest, s, e),
                          Tags={"app": "aadya-backoffice"}, StatusUpdateInterval="SECONDS_60")["Job"]
    return {"state": "processing", "jobId": job["Id"], "start": s, "end": e,
            "videoKey": f"{FOLDER}{dest}-google.mp4", "coverKey": f"{FOLDER}{dest}-cover.{idx:07d}.jpg", "coverPrefix": f"{FOLDER}{dest}-cover.",
            "startedAt": iso(now_ist()), "old": (r.get("googleClip") or {}).get("videoKey")}


def poll(clip):
    """Check a processing clip. Returns the updated record (state processing / ready / error)."""
    if (clip or {}).get("state") != "processing" or not clip.get("jobId"):
        return clip
    job = mc().get_job(Id=clip["jobId"])["Job"]
    st = job.get("Status")
    if st == "COMPLETE":
        out = dict(clip, state="ready", readyAt=iso(now_ist()))
        for g in job.get("OutputGroupDetails", []):
            for o in g.get("OutputDetails", []):
                if o.get("DurationInMs"):
                    out["durationMs"] = o["DurationInMs"]
        return out
    if st in ("ERROR", "CANCELED"):
        return dict(clip, state="error", error=(job.get("ErrorMessage") or st)[:300])
    return dict(clip, progress=job.get("JobPercentComplete"))


def no_music_settings(bucket, src_key, dest_base):
    """Same video, audio track dropped. Used for YouTube when the reel has a film song."""
    return {
        "TimecodeConfig": {"Source": "ZEROBASED"},
        "Inputs": [{"FileInput": f"s3://{bucket}/{src_key}", "TimecodeSource": "ZEROBASED", "VideoSelector": {}}],
        "OutputGroups": [{"Name": "File", "OutputGroupSettings": {"Type": "FILE_GROUP_SETTINGS",
                                                                 "FileGroupSettings": {"Destination": f"s3://{bucket}/{FOLDER}{dest_base}"}},
                          "Outputs": [{"NameModifier": "-yt-nomusic",
                                       "ContainerSettings": {"Container": "MP4", "Mp4Settings": {"MoovPlacement": "PROGRESSIVE_DOWNLOAD"}},
                                       "VideoDescription": {"CodecSettings": {"Codec": "H_264", "H264Settings": {
                                           "RateControlMode": "QVBR", "QvbrSettings": {"QvbrQualityLevel": 8},
                                           "MaxBitrate": 8000000, "SceneChangeDetect": "TRANSITION_DETECTION"}}}}]}],
    }


def start_no_music(r, bucket=None):
    """Start the music-free copy for YouTube. Returns {jobId, file, state}."""
    bucket = bucket or os.environ["MEDIA_BUCKET"]
    dest = base_name(r)
    job = mc().create_job(Role=os.environ["MC_ROLE"], Settings=no_music_settings(bucket, r["videoKey"], dest),
                          Tags={"app": "aadya-backoffice"})["Job"]
    return {"state": "processing", "jobId": job["Id"], "file": f"{FOLDER}{dest}-yt-nomusic.mp4", "startedAt": iso(now_ist())}
