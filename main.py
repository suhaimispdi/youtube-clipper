from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
import os
import re
import yt_dlp

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

OUTPUT_DIR = "downloads_result"
os.makedirs(OUTPUT_DIR, exist_ok=True)

progress_status = {"percent": "0%", "speed": "0MiB/s", "eta": "00:00"}

def ytdl_hook(d):
    global progress_status
    if d['status'] == 'downloading':
        str_bytes = d.get('_percent_str', '0.0%')
        clean_percent = re.sub(r'\x1b\[[0-9;]*m', '', str_bytes).strip()
        
        str_speed = d.get('_speed_str', '0MiB/s')
        clean_speed = re.sub(r'\x1b\[[0-9;]*m', '', str_speed).strip()
        
        str_eta = d.get('_eta_str', '00:00')
        clean_eta = re.sub(r'\x1b\[[0-9;]*m', '', str_eta).strip()
        
        progress_status["percent"] = clean_percent
        progress_status["speed"] = clean_speed
        progress_status["eta"] = clean_eta
    elif d['status'] == 'finished':
        progress_status["percent"] = "100%"

class ClipRequest(BaseModel):
    url: str
    start_time: int
    end_time: int
    resolution: str

@app.get("/")
def home():
    return {"message": "Server Backend Aktif!"}

@app.get("/api/progress")
def get_progress():
    global progress_status
    return progress_status

@app.post("/api/clip")
def clip_video(request: ClipRequest):
    global progress_status
    try:
        progress_status = {"percent": "0%", "speed": "0MiB/s", "eta": "00:00"}
        
        if "youtube.com" not in request.url and "youtu.be" not in request.url:
            raise HTTPException(status_code=400, detail="URL YouTube tidak valid!")

        # KUNCI UTAMA: Kita kunci nama file keluaran langsung berakhiran .mp4 di template-nya
        output_filename = f"cut_{request.start_time}_{request.end_time}.mp4"
        output_path = os.path.join(OUTPUT_DIR, output_filename)
        
        if os.path.exists(output_path):
            os.remove(output_path)

        # Penentuan format resolusi terbaik
        if request.resolution == "1080p":
            res_format = "bestvideo[height=1080]+bestaudio/best"
        elif request.resolution == "720p":
            res_format = "bestvideo[height=720]+bestaudio/best"
        elif request.resolution == "480p":
            res_format = "bestvideo[height=480]+bestaudio/best"
        else:
            res_format = "best[height=360]/best"

        ydl_opts = {
            'format': res_format,
            'force_keyframes_at_cuts': True,
            # Menggunakan jalur absolut file .mp4 langsung tanpa extensi dinamis %(ext)s
            'outtmpl': output_path, 
            'download_ranges': yt_dlp.utils.download_range_func(None, [(request.start_time, request.end_time)]),
            'quiet': False,
            'nocheckcertificate': True,
            'progress_hooks': [ytdl_hook],
            # SOLUSI SAKTI: Memaksa proses penyatuan video (VP9/AV1) & audio (AAC) langsung masuk wadah MP4 murni
            'merge_output_format': 'mp4',
            'remux_video': 'mp4',
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([request.url])

        # Validasi kepastian file MP4 murni terbentuk
        if not os.path.exists(output_path):
            raise HTTPException(status_code=500, detail="File potongan .mp4 gagal dibuat oleh sistem.")

        return {
            "status": "success",
            "message": "Video berhasil dipotong!",
            "download_url": f"http://127.0.0.1:8000/api/download/{output_filename}"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/download/{filename}")
def download_file(filename: str):
    file_path = os.path.join(OUTPUT_DIR, filename)
    if os.path.exists(file_path):
        return FileResponse(path=file_path, media_type='video/mp4', filename=filename)
    raise HTTPException(status_code=404, detail="File tidak ditemukan!")