// The loudest a sound plays: never exactly 1. Linux's sound system remembers the last volume per program, also
// after a restart, and a piece of music that faded out leaves 0 behind. WebKitGTK sets the volume of a new sound
// only if it differs from its default (1); at 1 the sound would stay at the remembered 0, silent. 0.99 is set,
// and nobody hears the difference (0.09 dB).
export const MAX_VOLUME = 0.99;
