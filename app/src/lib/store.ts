/** A minimal observable value. Views subscribe; nothing re-renders unless it subscribed. */

export class Store<T> {
  private readonly subs = new Set<(v: T, prev: T) => void>();

  constructor(private value: T) {}

  get(): T {
    return this.value;
  }

  set(next: T): void {
    const prev = this.value;
    if (Object.is(prev, next)) return;
    this.value = next;
    for (const fn of this.subs) fn(next, prev);
  }

  update(fn: (v: T) => T): void {
    this.set(fn(this.value));
  }

  /** Subscribe and get called immediately with the current value. */
  subscribe(fn: (v: T, prev: T) => void): () => void {
    this.subs.add(fn);
    fn(this.value, this.value);
    return () => this.subs.delete(fn);
  }
}

/** A typed event bus for one-off notifications between views. */
export class Emitter<E extends Record<string, unknown>> {
  private readonly subs = new Map<keyof E, Set<(p: never) => void>>();

  on<K extends keyof E>(event: K, fn: (payload: E[K]) => void): () => void {
    const set = this.subs.get(event) ?? new Set();
    set.add(fn as (p: never) => void);
    this.subs.set(event, set);
    return () => set.delete(fn as (p: never) => void);
  }

  emit<K extends keyof E>(event: K, payload: E[K]): void {
    for (const fn of this.subs.get(event) ?? []) (fn as (p: E[K]) => void)(payload);
  }
}
