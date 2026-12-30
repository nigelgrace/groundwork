type State = "stopped" | "playing" | "paused";

interface Options {
  state: State;
  muted: boolean;
}

export class Player {
  private state: State = "stopped";
  private history: { at: number }[] = [];
  private track: string | null = null;

  async play(track: string): Promise<void> {
    this.track = track;
    await this.prepare(track);
    this.state = "playing";
  }

  stop(): void {
    this.state = "stopped";
    this.track = null;
  }

  private async prepare(track: string): Promise<{ ok: boolean }> {
    return { ok: track.length > 0 };
  }
}
