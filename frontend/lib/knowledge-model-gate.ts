/** Per-page admission, not proof that a cancelled upstream operation stopped. */
export class KnowledgeModelGate {
  active: AbortController | null = null;
  uncertain = false;

  acquire(controller: AbortController): boolean {
    if (this.active || this.uncertain) return false;
    this.active = controller;
    return true;
  }

  finish(controller: AbortController, uncertain = false): void {
    if (this.active !== controller) return;
    this.active = null;
    this.uncertain = uncertain;
  }

  cancel(): void {
    const controller = this.active;
    if (!controller) return;
    // Detach before abort: a late completion must not unlock a later request.
    this.active = null;
    this.uncertain = true;
    controller.abort();
  }

  confirmFinished(): void {
    if (!this.active) this.uncertain = false;
  }
}
