"""Zero-dependency SDL2 PCM tone synthesizer for RG35XX H speaker audio feedback."""

import math
import array
import ctypes


SDL_INIT_AUDIO = 0x00000010
AUDIO_S16LSB = 0x8010


class SDL_AudioSpec(ctypes.Structure):
    _fields_ = [
        ("freq", ctypes.c_int),
        ("format", ctypes.c_uint16),
        ("channels", ctypes.c_uint8),
        ("silence", ctypes.c_uint8),
        ("samples", ctypes.c_uint16),
        ("padding", ctypes.c_uint16),
        ("size", ctypes.c_uint32),
        ("callback", ctypes.c_void_p),
        ("userdata", ctypes.c_void_p),
    ]


class SoundFX:
    """Synthesizes crisp DJI/ESC-style chimes directly through SDL2 audio."""

    SAMPLE_RATE = 22050

    def __init__(self, sdl_lib):
        self.sdl = sdl_lib
        self.dev_id = 0
        self.enabled = False
        self._init_audio()

    def _init_audio(self):
        try:
            self.sdl.SDL_InitSubSystem.argtypes = [ctypes.c_uint32]
            self.sdl.SDL_InitSubSystem.restype = ctypes.c_int
            self.sdl.SDL_OpenAudioDevice.argtypes = [
                ctypes.c_char_p,
                ctypes.c_int,
                ctypes.POINTER(SDL_AudioSpec),
                ctypes.POINTER(SDL_AudioSpec),
                ctypes.c_int,
            ]
            self.sdl.SDL_OpenAudioDevice.restype = ctypes.c_uint32
            self.sdl.SDL_PauseAudioDevice.argtypes = [ctypes.c_uint32, ctypes.c_int]
            self.sdl.SDL_ClearQueuedAudio.argtypes = [ctypes.c_uint32]
            self.sdl.SDL_QueueAudio.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
            self.sdl.SDL_QueueAudio.restype = ctypes.c_int
            self.sdl.SDL_CloseAudioDevice.argtypes = [ctypes.c_uint32]

            if self.sdl.SDL_InitSubSystem(SDL_INIT_AUDIO) != 0:
                return

            want = SDL_AudioSpec()
            want.freq = self.SAMPLE_RATE
            want.format = AUDIO_S16LSB
            want.channels = 1
            want.samples = 512
            want.callback = None
            want.userdata = None

            have = SDL_AudioSpec()
            dev = self.sdl.SDL_OpenAudioDevice(None, 0, ctypes.byref(want), ctypes.byref(have), 0)
            if dev > 0:
                self.dev_id = dev
                self.sdl.SDL_PauseAudioDevice(self.dev_id, 0)
                self.enabled = True
        except Exception:
            self.enabled = False

    def close(self):
        if self.enabled and self.dev_id > 0:
            try:
                self.sdl.SDL_CloseAudioDevice(self.dev_id)
            except Exception:
                pass
        self.enabled = False
        self.dev_id = 0

    def _build_notes(self, notes, volume=0.28):
        """Build 16-bit signed mono PCM bytes from [(freq_hz, duration_ms, gap_ms), ...]."""
        buf = array.array("h")
        sr = self.SAMPLE_RATE
        amp = int(32767 * max(0.0, min(1.0, volume)))
        fade_samples = max(1, int(sr * 0.006))

        for freq, dur_ms, gap_ms in notes:
            n_samples = max(1, int(sr * (dur_ms / 1000.0)))
            omega = 2.0 * math.pi * freq / sr
            for i in range(n_samples):
                env = 1.0
                if i < fade_samples:
                    env = i / float(fade_samples)
                elif i > n_samples - fade_samples:
                    env = max(0.0, (n_samples - i) / float(fade_samples))
                # Soft triangle-sine blend for rich piezo/drone tone
                s = math.sin(omega * i) + 0.18 * math.sin(2.0 * omega * i)
                val = int(max(-32767, min(32767, s * amp * env)))
                buf.append(val)
            if gap_ms > 0:
                buf.extend([0] * int(sr * (gap_ms / 1000.0)))

        return buf.tobytes()

    def _play(self, notes, volume=0.28, interrupt=True):
        if not self.enabled or self.dev_id == 0:
            return
        try:
            pcm = self._build_notes(notes, volume=volume)
            if interrupt:
                self.sdl.SDL_ClearQueuedAudio(self.dev_id)
            self.sdl.SDL_QueueAudio(self.dev_id, pcm, len(pcm))
        except Exception:
            pass

    # -------------------------------------------------------------------------
    # Named Robotics & Drone Audio Cues
    # -------------------------------------------------------------------------
    def play_tick(self, step=0):
        freq = 640.0 + step * 120.0
        self._play([(freq, 40, 0)], volume=0.18, interrupt=True)

    def play_armed(self):
        # Ascending DJI-style 4-note ready chime (C5 -> E5 -> G5 -> C6)
        self._play([
            (523.25, 85, 20),
            (659.25, 85, 20),
            (783.99, 85, 20),
            (1046.50, 175, 0),
        ], volume=0.30, interrupt=True)

    def play_disarmed(self):
        # Descending calm disarm chime (G5 -> E5 -> C5)
        self._play([
            (783.99, 85, 20),
            (659.25, 85, 20),
            (523.25, 165, 0),
        ], volume=0.28, interrupt=True)

    def play_bound(self):
        self._play([
            (659.25, 70, 25),
            (880.00, 120, 0),
        ], volume=0.25, interrupt=True)

    def play_unbound(self):
        self._play([
            (587.33, 70, 20),
            (440.00, 100, 0),
        ], volume=0.22, interrupt=True)

    def play_estop(self):
        self._play([
            (987.77, 90, 45),
            (987.77, 130, 0),
        ], volume=0.32, interrupt=True)

    def play_error(self):
        self._play([
            (280.0, 110, 0),
        ], volume=0.24, interrupt=True)
