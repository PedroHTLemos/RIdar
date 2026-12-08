import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { watchHealth } from "./health";

describe("watchHealth", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("não avisa quando /health responde antes do tempo limite", async () => {
    const onWaking = vi.fn();
    const result = watchHealth(() => Promise.resolve(true), onWaking, 2000);

    await expect(result).resolves.toBe(true);
    vi.advanceTimersByTime(5000);
    expect(onWaking).not.toHaveBeenCalled();
  });

  it("avisa quando /health passa do tempo limite e continua esperando a resposta", async () => {
    const onWaking = vi.fn();
    let finish: (value: boolean) => void = () => undefined;
    const pending = new Promise<boolean>((resolve) => {
      finish = resolve;
    });
    const result = watchHealth(() => pending, onWaking, 2000);

    vi.advanceTimersByTime(2000);
    expect(onWaking).toHaveBeenCalledTimes(1);

    finish(true);
    await expect(result).resolves.toBe(true);
  });
});
