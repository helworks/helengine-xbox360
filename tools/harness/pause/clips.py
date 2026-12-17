"""Private excerpt. Keep the 1 ms Matroska timestamps and crop only the 25-row Xenia menu."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import continuous
from surface import check


def probe(path):
    data = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,codec_tag_string,width,height,avg_frame_rate,time_base,duration"
        ":packet=pts", "-show_packets", "-of", "json", str(path)]))
    stream, = data["streams"]
    check(stream["time_base"] == "1/1000", "video clock")
    return stream, sorted(int(p["pts"]) for p in data["packets"])


def read(root, name):
    return json.loads((root/name).read_bytes())


def window(root, pts):
    info = read(root, "capture.json")
    origin = continuous.stamps((root/"capture.log").read_text(errors="replace"))[0]
    origin += info["start"][0] - info["start"][1]
    events = []
    with (root/"calls.jsonl").open("rb") as f:
        for line in f:
            row = json.loads(line)
            events.append((row["name"], (row["start_ns"]-origin)/1e6, (row["end_ns"]-origin)/1e6))
    resume = [e for e in events if e[0] == "resume"]
    check(len(resume) == 9, "resume count")
    def free(t):
        return not any(a < t < b for _, a, b in events)
    start = max(p for p in pts if p-pts[0] <= resume[-2][1]-4000 and free(p-pts[0]))
    end = min(p for p in pts if p-pts[0] >= resume[-2][2]+4500 and free(p-pts[0]))
    check(8000 < end-start < 30000, "excerpt length")
    return start, end, origin


def image_means(args):
    data = subprocess.check_output([*args, "-fps_mode", "passthrough", "-enc_time_base", "1:1000",
                                    "-an", "-f", "rawvideo",
                                    "-pix_fmt", "gray", "-"])
    length = 320*180
    check(len(data) % length == 0, "partial decoded frame")
    return [data[i:i+length] for i in range(0,len(data),length)]


def distance(a, b):
    return sum(abs(i-j) for i,j in zip(a,b)) / len(a)


def compare(reference, clip, changes):
    check(len(clip) == len(reference) > 60, "decoded frame count")
    modified = [i for i in range(1,len(reference)) if reference[i] != reference[i-1]]
    check(len(modified) >= 10 and changes == modified, "insufficient change coverage")
    for i in modified:
        old, new = reference[i-1], reference[i]
        check(distance(clip[i], new) < distance(clip[i], old) and
              distance(clip[i-1], old) < distance(clip[i-1], new), "frame alignment")
    return len(modified)


def produce(root, out, select=window):
    master = root / "master.mkv"
    check(continuous.digest(master) == read(root, "capture.json")["files"]["master.mkv"], "master digest")
    _, pts = probe(master)
    start, end, origin = select(root, pts)
    selected = [p-start for p in pts if start <= p < end]
    out.mkdir()
    command = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-threads", "2"]
    source = [*command, "-copyts", "-ss", f"{max(0,start-pts[0]-1000)/1000:.3f}", "-i", str(master)]
    crop = f"trim=start_pts={start}:end_pts={end},setpts=PTS-STARTPTS,crop=1280:720:0:25"
    gray = "format=gray,scale=320:180:flags=area"
    reference = image_means([*source, "-vf", crop+","+gray])
    check(len(reference) == len(selected), "master timestamps")
    changes = [i for i in range(1, len(reference)) if reference[i] != reference[i-1]]
    summary = dict(originNs=origin, clipWindow=dict(startS=(start-pts[0])/1000, endS=(end-pts[0])/1000),
                   first=pts.index(start), frames=len(selected), clips=[])
    for name, codec, extra in (("clip.mp4", "libx265", ["-tag:v", "hvc1", "-x265-params",
                                  "pools=2:frame-threads=1:log-level=error"]), ("clip-h264.mp4", "libx264", [])):
        path = out/name
        subprocess.run([*source, "-vf", crop, "-an", "-c:v", codec, "-threads", "2", "-preset", "medium",
                        "-crf", "18", *extra, "-pix_fmt", "yuv420p", "-fps_mode", "passthrough",
                        "-enc_time_base", "1:1000", "-video_track_timescale", "1000",
                        "-movflags", "+faststart", "-map_metadata", "-1", str(path)], check=True)
        stream, encoded = probe(path)
        check(len(selected) == len(encoded) and all(abs(a-b) <= 1 for a,b in zip(selected,encoded)), "clip PTS")
        check(path.stat().st_size <= 2_000_000 and (stream["width"], stream["height"]) == (1280,720),
              "clip size")
        clip = image_means([*command, "-i", str(path), "-vf", gray])
        count = compare(reference, clip, changes)
        n,d = stream["avg_frame_rate"].split("/")
        summary["clips"].append(dict(path=name, sha256=sha256(path.read_bytes()).hexdigest(),
                                    fps=int(n)/int(d), durationS=float(stream["duration"]), changes=count,
                                    bytes=path.stat().st_size))
    (out/"clips.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    print(json.dumps(produce(**vars(parser.parse_args()))))
