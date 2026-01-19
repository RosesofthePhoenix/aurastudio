(function () {
  function isEditableTarget(target) {
    if (!target) return false;
    const tag = target.tagName || "";
    return tag === "INPUT" || tag === "TEXTAREA" || target.isContentEditable;
  }

  function setFullscreenClass(enabled) {
    document.body.classList.toggle("resonance-fullscreen", enabled);
  }

  function toggleFullscreen() {
    const enabled = !!document.fullscreenElement;
    if (!enabled) {
      const root = document.documentElement;
      if (root && root.requestFullscreen) {
        root.requestFullscreen();
      }
      setFullscreenClass(true);
    } else {
      if (document.exitFullscreen) {
        document.exitFullscreen();
      }
      setFullscreenClass(false);
    }
  }

  function attachVideoEndListener() {
    const video = document.getElementById("rd-video");
    if (!video || video.dataset.resonanceHooked) return;
    video.dataset.resonanceHooked = "1";
    video.addEventListener("ended", function () {
      try {
        video.pause();
      } catch (e) {}
      window.location.pathname = "/review";
    });
  }

  function attachFullscreenHandlers() {
    if (document.body.dataset.resonanceFsHooked) return;
    document.body.dataset.resonanceFsHooked = "1";

    document.addEventListener("fullscreenchange", function () {
      setFullscreenClass(!!document.fullscreenElement);
    });

    document.addEventListener("keydown", function (evt) {
      if (evt.key === "f" || evt.key === "F") {
        if (isEditableTarget(evt.target)) return;
        evt.preventDefault();
        toggleFullscreen();
      }
    });

    document.addEventListener("click", function (evt) {
      const btn = evt.target && evt.target.closest && evt.target.closest("#rd-fullscreen-btn");
      if (btn) {
        evt.preventDefault();
        toggleFullscreen();
      }
    });
  }

  function tick() {
    attachVideoEndListener();
    attachFullscreenHandlers();
  }

  setInterval(tick, 500);
})();
