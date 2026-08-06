"use client";

type ChimeNote = {
  frequency: number;
  startOffset: number;
  duration: number;
};

let sharedAudioContext: AudioContext | null = null;

function getAudioContext(): AudioContext | null {
  if (typeof window === "undefined") {
    return null;
  }

  const AudioContextCtor =
    window.AudioContext ??
    (window as unknown as { webkitAudioContext?: typeof AudioContext })
      .webkitAudioContext;

  if (!AudioContextCtor) {
    return null;
  }

  if (!sharedAudioContext) {
    sharedAudioContext = new AudioContextCtor();
  }

  return sharedAudioContext;
}

/**
 * Tarayıcılar, kullanıcı bir etkileşimde bulunmadan sesin otomatik
 * başlamasını (autoplay) engeller. Bu fonksiyon, kullanıcı sayfada herhangi
 * bir yere tıkladığında/dokunduğunda `AudioContext`'i "kilitsiz" hale
 * getirerek daha sonra gelecek realtime bildirimlerinin sesini çalabilmesini
 * garanti eder. Bir bileşenin `useEffect`'i içinde bir kere çağrılması yeterlidir.
 */
export function unlockAudioOnFirstInteraction(): () => void {
  if (typeof window === "undefined") {
    return () => {};
  }

  const unlock = () => {
    const ctx = getAudioContext();
    if (ctx && ctx.state === "suspended") {
      void ctx.resume();
    }
  };

  window.addEventListener("pointerdown", unlock, { once: true });
  window.addEventListener("keydown", unlock, { once: true });

  return () => {
    window.removeEventListener("pointerdown", unlock);
    window.removeEventListener("keydown", unlock);
  };
}

function playTones(notes: ChimeNote[], peakGain: number) {
  const ctx = getAudioContext();
  if (!ctx) {
    return;
  }

  if (ctx.state === "suspended") {
    void ctx.resume();
  }

  const now = ctx.currentTime;

  for (const { frequency, startOffset, duration } of notes) {
    const oscillator = ctx.createOscillator();
    const gainNode = ctx.createGain();

    oscillator.type = "sine";
    oscillator.frequency.value = frequency;

    const startTime = now + startOffset;
    const endTime = startTime + duration;

    gainNode.gain.setValueAtTime(0, startTime);
    gainNode.gain.linearRampToValueAtTime(peakGain, startTime + 0.02);
    gainNode.gain.exponentialRampToValueAtTime(0.0001, endTime);

    oscillator.connect(gainNode);
    gainNode.connect(ctx.destination);

    oscillator.start(startTime);
    oscillator.stop(endTime + 0.05);
  }
}

/**
 * Mutfak/garson ekranı: `orders` tablosuna yeni bir sipariş düştüğünde
 * çalınan, dikkat çekici bir zil/bip sesi (Web Audio API ile üretilir,
 * herhangi bir ses dosyasına ihtiyaç duymaz).
 */
export function playNewOrderChime() {
  playTones(
    [
      { frequency: 880, startOffset: 0, duration: 0.16 },
      { frequency: 1108.73, startOffset: 0.17, duration: 0.16 },
      { frequency: 1318.51, startOffset: 0.34, duration: 0.3 },
    ],
    0.22
  );
}

/**
 * Müşteri ekranı: siparişi "Hazır" (READY) olduğunda çalınan, daha hafif
 * bir bildirim sesi.
 */
export function playOrderReadyChime() {
  playTones(
    [
      { frequency: 987.77, startOffset: 0, duration: 0.18 },
      { frequency: 1318.51, startOffset: 0.13, duration: 0.32 },
    ],
    0.14
  );
}
