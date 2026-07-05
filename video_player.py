# video_player.py
# โมดูลควบคุมการเล่นวิดีโอ (เครื่องยนต์หลัก)
# นำเครื่องยนต์ที่ผ่านการทดสอบมาแล้วมาใช้:
#   - รองรับทั้ง HTML5 <video> และ YouTube iframe
#   - อ่านความยาวจริงของคลิป แล้วรอจนเล่นถึงท้าย
#   - กด Play เมื่อหยุด, บังคับความเร็วปกติ, ไม่ข้าม ไม่เลื่อนเวลา
#   - รอ event ended จริง (อิงเวลาเล่นจริงด้วย)
#
# ต่างจากเวอร์ชันเดิม: เวอร์ชันนี้เล่น "เฉพาะ EP. ที่ผู้ใช้เลือก" ทีละตัว
#                    (ลูปการเลือกอยู่ที่ UI ไม่ใช่ในไฟล์นี้)

import re
import time
import config


class VideoPlayer:
    """คลาสควบคุมการเล่นวิดีโอ 1 คลิปจนจบ"""

    def __init__(self, browser, logger, status_callback=None, stop_flag=None):
        self.browser = browser
        self.logger = logger
        self.status_callback = status_callback  # ฟังก์ชันอัปเดต GUI
        self.stop_flag = stop_flag              # ฟังก์ชันเช็คการกด Stop

    # ---------- ฟังก์ชันช่วยเหลือ ----------

    def _update_status(self, **kwargs):
        """ส่งสถานะกลับไปแสดงบน GUI"""
        if self.status_callback:
            self.status_callback(**kwargs)

    def _should_stop(self):
        return self.stop_flag() if self.stop_flag else False

    def _format_time(self, seconds):
        """แปลงวินาทีเป็น HH:MM:SS หรือ MM:SS"""
        seconds = int(seconds)
        h = seconds // 3600
        m = (seconds % 3600) // 60
        s = seconds % 60
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"

    # ---------- ค้นหา frame ที่มีวิดีโอ ----------

    def _find_video_frame(self):
        """
        ค้นหา frame ที่มีวิดีโอ (ให้ priority YouTube iframe ก่อน)
        คืนค่า (frame, duration_seconds)
        """
        page = self.browser.page
        yt_frame, yt_dur = None, 0.0
        fb_frame, fb_dur = page, 0.0

        JS = """
        () => {
            let maxDur = 0;
            for (const v of document.querySelectorAll('video')) {
                if (isFinite(v.duration) && v.duration > maxDur) maxDur = v.duration;
            }
            if (maxDur === 0) {
                const yt = document.querySelector('#movie_player')
                         || document.querySelector('.html5-video-player');
                if (yt && typeof yt.getDuration === 'function') {
                    const d = yt.getDuration();
                    if (isFinite(d) && d > 0) maxDur = d;
                }
            }
            if (maxDur === 0 && typeof ytInitialPlayerResponse !== 'undefined') {
                const len = (ytInitialPlayerResponse.videoDetails || {}).lengthSeconds;
                if (len) maxDur = parseFloat(len);
            }
            return maxDur;
        }
        """
        for frame in page.frames:
            is_youtube = 'youtube.com' in (frame.url or '')
            try:
                dur = frame.evaluate(JS)
                if not dur or float(dur) <= 0:
                    continue
                dur = float(dur)
                if is_youtube:
                    if dur > yt_dur:
                        yt_dur, yt_frame = dur, frame
                else:
                    if dur > fb_dur:
                        fb_dur, fb_frame = dur, frame
            except Exception:
                continue

        if yt_frame and yt_dur > 0:
            return yt_frame, yt_dur
        return fb_frame, fb_dur

    def find_video(self, timeout=None):
        """
        ตรวจหาวิดีโอในหน้าเว็บ รองรับทั้ง HTML5 video และ YouTube iframe
        คืนค่า True ถ้าเจอ
        """
        if timeout is None:
            timeout = config.VIDEO_FIND_TIMEOUT

        self._update_status(status="กำลังค้นหาวิดีโอ...")
        start = time.time()
        while time.time() - start < timeout:
            if self._should_stop():
                return False

            # ค้นหา YouTube iframe ก่อน
            for frame in self.browser.page.frames:
                if 'youtube.com' in (frame.url or ''):
                    try:
                        has = frame.evaluate(
                            "() => document.querySelector('#movie_player') !== null "
                            "|| document.querySelectorAll('video').length > 0"
                        )
                        if has:
                            self.logger.log_info("พบ YouTube player ใน iframe - รอโหลด metadata")
                            self._wait_for_metadata(max_wait=45)
                            return True
                    except Exception:
                        continue

            # Fallback: video ทั่วไป
            for frame in self.browser.page.frames:
                try:
                    has = frame.evaluate(
                        "() => document.querySelectorAll('video').length > 0 "
                        "|| document.querySelector('.html5-video-player') !== null "
                        "|| document.querySelector('#movie_player') !== null"
                    )
                    if has:
                        self.logger.log_info("พบวิดีโอ (non-YouTube) - รอโหลด metadata")
                        self._wait_for_metadata(max_wait=30)
                        return True
                except Exception:
                    continue

            time.sleep(1)

        self.logger.log_info("ไม่พบวิดีโอในหน้านี้")
        return False

    def _wait_for_metadata(self, max_wait=30):
        """รอให้วิดีโอโหลด metadata (อ่านความยาวได้)"""
        start = time.time()
        while time.time() - start < max_wait:
            if self._should_stop():
                return
            _, dur = self._find_video_frame()
            if dur > 1:
                self.logger.log_info(f"โหลดข้อมูลคลิปเสร็จ (ความยาว {self._format_time(dur)})")
                return
            time.sleep(0.5)
        self.logger.log_info("รอข้อมูลคลิปไม่ครบกำหนด - เริ่มเล่นต่อ")

    def _get_video_duration(self, max_wait=30):
        """
        อ่านความยาววิดีโอ (รอจนได้ค่าจริง >= 30 วินาที)
        กันรับ background video สั้น ๆ มาแทน
        คืนค่า (duration_seconds, frame)
        """
        start = time.time()
        best_dur, best_frame = 0.0, self.browser.page
        while time.time() - start < max_wait:
            if self._should_stop():
                return 0.0, self.browser.page
            frame, dur = self._find_video_frame()
            if dur > best_dur:
                best_dur, best_frame = dur, frame
            if best_dur >= 30:
                return best_dur, best_frame
            time.sleep(1)
        return best_dur, best_frame

    def _force_play(self, frame):
        """กด Play + บังคับ playbackRate = 1 (รองรับ HTML5 + YouTube)"""
        try:
            frame.evaluate(
                """
                () => {
                    const v = document.querySelector('video');
                    if (v) {
                        v.playbackRate = 1.0;
                        if (v.paused && !v.ended) v.play();
                        return;
                    }
                    const yt = document.querySelector('#movie_player')
                             || document.querySelector('.html5-video-player');
                    if (yt) {
                        if (typeof yt.setPlaybackRate === 'function') yt.setPlaybackRate(1);
                        if (typeof yt.playVideo === 'function') yt.playVideo();
                    }
                }
                """
            )
        except Exception:
            pass

    def _read_video_state(self, frame):
        """
        อ่านสถานะวิดีโอปัจจุบัน (รองรับ HTML5 + YouTube)
        YouTube states: -1=unstarted, 0=ended, 1=playing, 2=paused, 3=buffering, 5=cued
        คืนค่า dict หรือ None
        """
        try:
            return frame.evaluate(
                """
                () => {
                    const yt = document.querySelector('#movie_player')
                             || document.querySelector('.html5-video-player');
                    if (yt && typeof yt.getCurrentTime === 'function') {
                        const s = yt.getPlayerState();
                        return {
                            currentTime: yt.getCurrentTime(),
                            duration: yt.getDuration(),
                            paused: s === 2,
                            ended: s === 0,
                            loading: s === -1 || s === 3 || s === 5,
                            ytState: s,
                            playbackRate: (typeof yt.getPlaybackRate === 'function') ? yt.getPlaybackRate() : 1.0
                        };
                    }
                    const v = document.querySelector('video');
                    if (v && isFinite(v.duration) && v.duration > 0) {
                        return {
                            currentTime: v.currentTime,
                            duration: v.duration,
                            paused: v.paused && !v.ended,
                            ended: v.ended,
                            loading: false,
                            ytState: null,
                            playbackRate: v.playbackRate
                        };
                    }
                    if (v) {
                        return {currentTime: v.currentTime, duration: 0, paused: false,
                                ended: false, loading: true, ytState: null, playbackRate: v.playbackRate};
                    }
                    return null;
                }
                """
            )
        except Exception:
            return None

    # ---------- เล่นวิดีโอจนจบ ----------

    def play_until_end(self, unit_name, episode_name):
        """
        เล่นวิดีโอจนจบ โดยอิงจากความยาวจริงของคลิป
        คืนค่า:
          'completed' = เล่นจบสมบูรณ์
          'stopped'   = ผู้ใช้กด Stop
          'failed'    = หาวิดีโอ/ความยาวไม่ได้
        """
        page = self.browser.page
        url = self.browser.get_current_url()
        self.logger.log_start(unit_name, episode_name, url)
        self._update_status(status="กำลังอ่านความยาวคลิป...")

        # ===== อ่าน duration =====
        dur, video_frame = self._get_video_duration(max_wait=30)
        if dur <= 0:
            self.logger.log_info("อ่านความยาวคลิปไม่ได้ - รอเพิ่ม 10 วินาที")
            time.sleep(10)
            dur, video_frame = self._get_video_duration(max_wait=30)
        if dur <= 0:
            self.logger.log_error("อ่านความยาวคลิปไม่ได้เลย - ข้ามคลิปนี้")
            self.logger.log_end(unit_name, episode_name, url, "00:00", status="Failed")
            return 'failed'

        dur_str = self._format_time(dur)
        self.logger.log_info(f"ความยาวคลิป: {dur_str} ({dur:.0f} วินาที)")

        # ===== กด Play + อ่านตำแหน่งเริ่มต้น =====
        self._force_play(video_frame)
        time.sleep(1.5)
        init = self._read_video_state(video_frame)
        initial_ct = float((init.get("currentTime") or 0)) if init else 0.0
        self.logger.log_info(f"ตำแหน่งเริ่มต้น: {initial_ct:.1f}s จาก {dur:.0f}s")

        # ถ้า resume ไว้ท้ายคลิป → rewind กลับต้น
        if initial_ct >= dur - 10:
            self.logger.log_info("วิดีโออยู่ท้ายคลิป - rewind กลับต้น")
            try:
                video_frame.evaluate(
                    """
                    () => {
                        const v = document.querySelector('video');
                        if (v) { v.currentTime = 0; return; }
                        const yt = document.querySelector('#movie_player')
                                 || document.querySelector('.html5-video-player');
                        if (yt && typeof yt.seekTo === 'function') yt.seekTo(0, true);
                    }
                    """
                )
            except Exception:
                pass
            initial_ct = 0.0
            time.sleep(1)
            self._force_play(video_frame)

        # ต้องเล่นเกิน initial_ct + 10 วิ ก่อนถึงจะถือว่าจบได้
        min_progress_ct = initial_ct + 10
        start_time = time.time()
        last_log, last_gui = 0, 0

        # ===== รอจนเล่นถึงท้ายคลิป =====
        while True:
            if self._should_stop():
                self.logger.log_info("ผู้ใช้สั่งหยุดระหว่างเล่นวิดีโอ")
                self.logger.log_end(unit_name, episode_name, url,
                                    self._format_time(time.time() - start_time), status="Stopped")
                return 'stopped'

            elapsed = time.time() - start_time
            state = self._read_video_state(video_frame)

            if state:
                ct = state.get("currentTime") or 0
                live_dur = state.get("duration") or dur
                yt_state = state.get("ytState")

                truly_ended = state.get("ended") and ct >= min_progress_ct
                near_end = ct >= live_dur - 2.0 and ct >= min_progress_ct

                # debug log ทุก 10 วิ
                if time.time() - last_log >= 10:
                    self.logger.log_info(
                        f"[state] ct={ct:.0f}s/{live_dur:.0f}s yt={yt_state} "
                        f"ended={state.get('ended')} paused={state.get('paused')}"
                    )
                    last_log = time.time()

                if truly_ended or near_end:
                    self.logger.log_info(f"วิดีโอเล่นจบ ({ct:.0f}/{live_dur:.0f}s)")
                    # รอให้วิดีโอ ended จริงก่อน navigate ออก
                    # กันกรณี platform บันทึกเวลาผ่าน ended event หรือ heartbeat นาทีสุดท้าย
                    if not state.get("ended"):
                        try:
                            page.bring_to_front()
                        except Exception:
                            pass
                        remaining = max(0, live_dur - ct)
                        deadline = remaining + 15  # รอสูงสุด: เวลาที่เหลือ + 15 วิ buffer
                        self.logger.log_info(
                            f"รอวิดีโอ ended จริง (สูงสุด {deadline:.0f}s)"
                        )
                        w_start = time.time()
                        while time.time() - w_start < deadline:
                            chk = self._read_video_state(video_frame)
                            if chk and chk.get("ended"):
                                self.logger.log_info("วิดีโอ ended แล้ว - รอ 5s ให้ platform บันทึก")
                                time.sleep(5)
                                break
                            time.sleep(0.5)
                        else:
                            self.logger.log_info("หมดเวลารอ ended - รอ 5s buffer แล้วออก")
                            time.sleep(5)
                    break

                # กด Play เฉพาะตอน PAUSED จริง
                if state.get("paused") and not state.get("ended") and not state.get("loading"):
                    self.logger.log_info(f"วิดีโอหยุดที่ {ct:.0f}s - กด Play")
                    self._force_play(video_frame)

                # บังคับความเร็วปกติ
                if state.get("playbackRate", 1.0) not in (None, 1.0):
                    self._force_play(video_frame)

                # อัปเดต GUI ทุก 1 วินาที (เวลา + progress)
                if time.time() - last_gui >= 1:
                    percent = min(100, (ct / live_dur) * 100) if live_dur > 0 else 0
                    self._update_status(
                        status="กำลังเล่น",
                        time_str=f"{self._format_time(ct)} / {self._format_time(live_dur)}",
                        percent=percent,
                    )
                    last_gui = time.time()

            # Safety net: เวลาจริงเกิน duration + 3 นาที
            if elapsed > dur + 180:
                self.logger.log_info(f"เวลาจริงเกิน duration + 3 นาที - ถือว่าจบ")
                break

            try:
                page.bring_to_front()
            except Exception:
                pass
            time.sleep(1)

        total = self._format_time(time.time() - start_time)
        self.logger.log_end(unit_name, episode_name, url, total, status="Success")
        return 'completed'
