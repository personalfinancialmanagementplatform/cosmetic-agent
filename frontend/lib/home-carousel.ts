export function getClosestFeatureIndex(track: HTMLElement): number {
  const cards = Array.from(
    track.querySelectorAll<HTMLElement>("[data-feature-card]"),
  );
  if (!cards.length) return 0;

  const trackRect = track.getBoundingClientRect();
  const trackCenter = trackRect.left + track.clientWidth / 2;
  let closestIndex = 0;
  let closestDistance = Number.POSITIVE_INFINITY;

  cards.forEach((card, index) => {
    const rect = card.getBoundingClientRect();
    const distance = Math.abs(rect.left + rect.width / 2 - trackCenter);
    if (distance < closestDistance) {
      closestDistance = distance;
      closestIndex = index;
    }
  });

  return closestIndex;
}

export function updateFeatureDepth(track: HTMLElement) {
  const cards = Array.from(
    track.querySelectorAll<HTMLElement>("[data-feature-card]"),
  );
  const prefersReducedMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)",
  ).matches;

  const supportsDepth = window.matchMedia(
    "(max-width: 768px), (min-width: 791px)",
  ).matches;

  if (!supportsDepth || prefersReducedMotion) {
    const closestIndex = getClosestFeatureIndex(track);
    cards.forEach((card, index) => {
      card.classList.remove("is-carousel-active");
      card.style.removeProperty("--mobile-card-scale");
      card.style.removeProperty("--mobile-card-depth");
      card.style.removeProperty("--mobile-card-lift");
      card.style.removeProperty("--mobile-card-tilt");
      card.style.removeProperty("--mobile-card-opacity");
      if (prefersReducedMotion && index === closestIndex) {
        card.classList.add("is-carousel-active");
      }
    });
    return;
  }

  const trackRect = track.getBoundingClientRect();
  const trackCenter = trackRect.left + trackRect.width / 2;
  const depthRange = Math.max(trackRect.width * 0.54, 1);

  const cardRects = cards.map((card) => card.getBoundingClientRect());

  cards.forEach((card, index) => {
    const cardRect = cardRects[index];
    if (!cardRect) return;
    const signedDistance =
      (cardRect.left + cardRect.width / 2 - trackCenter) / depthRange;
    const clampedDistance = Math.max(-1, Math.min(1, signedDistance));
    const distance = Math.abs(clampedDistance);

    card.style.setProperty(
      "--mobile-card-scale",
      (1.08 - distance * 0.36).toFixed(3),
    );
    card.style.setProperty(
      "--mobile-card-depth",
      `${(-108 * distance).toFixed(1)}px`,
    );
    card.style.setProperty(
      "--mobile-card-lift",
      `${(22 * distance).toFixed(1)}px`,
    );
    card.style.setProperty(
      "--mobile-card-tilt",
      `${(clampedDistance * -14).toFixed(1)}deg`,
    );
    card.style.setProperty(
      "--mobile-card-opacity",
      (1 - distance * 0.5).toFixed(3),
    );
    card.classList.toggle("is-carousel-active", distance < 0.2);
  });
}
