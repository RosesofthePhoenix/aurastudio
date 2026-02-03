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
    const enabled = !!(document.fullscreenElement || document.webkitFullscreenElement);
    if (!enabled) {
      const root = document.documentElement;
      if (root && root.requestFullscreen) {
        root.requestFullscreen();
      } else if (root && root.webkitRequestFullscreen) {
        root.webkitRequestFullscreen();
      }
      setFullscreenClass(true);
    } else {
      if (document.exitFullscreen) {
        document.exitFullscreen();
      } else if (document.webkitExitFullscreen) {
        document.webkitExitFullscreen();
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
      setFullscreenClass(!!(document.fullscreenElement || document.webkitFullscreenElement));
    });

    document.addEventListener("webkitfullscreenchange", function () {
      setFullscreenClass(!!(document.fullscreenElement || document.webkitFullscreenElement));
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

  function syncReviewPlaybackLine() {
    const video = document.getElementById("rd-review-video");
    const graphWrap = document.getElementById("rd-review-timeline");
    if (!video || !graphWrap || !window.Plotly) return;
    const plot = graphWrap.querySelector(".js-plotly-plot");
    if (!plot || !plot._fullLayout) return;
    const shapes = plot._fullLayout.shapes || [];
    if (!shapes.length) return;
    const idx = shapes.findIndex((shape) => shape && shape.name === "playback-line");
    if (idx < 0) return;
    const t = video.currentTime || 0;
    const update = {};
    update[`shapes[${idx}].x0`] = t;
    update[`shapes[${idx}].x1`] = t;
    window.Plotly.relayout(plot, update);
  }

  function attachPreviewHover() {
    const shells = document.querySelectorAll("[data-preview-shell]");
    shells.forEach((shell) => {
      if (shell.dataset.previewHooked) return;
      shell.dataset.previewHooked = "1";

      const video = shell.querySelector("video.preview-thumb-video");
      if (!video) return;

      function isPreviewAudioEnabled() {
        const flag = document.getElementById("rd-preview-audio-flag");
        return !!(flag && flag.dataset.enabled === "1");
      }

      function ensureLoaded() {
        const desired = video.dataset.previewSrc;
        if (!desired) return;
        const active = video.dataset.previewActiveSrc;
        if (active !== desired) {
          shell.classList.remove("preview-ready");
          try {
            video.pause();
            video.currentTime = 0;
          } catch (e) {}
          try {
            video.removeAttribute("src");
            video.load();
          } catch (e) {}
          video.src = desired;
          video.load();
          video.dataset.previewActiveSrc = desired;
        }
        if (!video.dataset.previewLoaded) {
          video.dataset.previewLoaded = "1";
        }
      }

      shell.addEventListener("mouseenter", function () {
        ensureLoaded();
        shell.classList.add("is-hovering");
        const audioEnabled = isPreviewAudioEnabled();
        try {
          video.muted = !audioEnabled;
          video.volume = audioEnabled ? 0.6 : 0.0;
        } catch (e) {}
        const playPromise = video.play();
        if (playPromise && typeof playPromise.catch === "function") {
          playPromise.catch(function () {});
        }
      });

      shell.addEventListener("mouseleave", function () {
        shell.classList.remove("is-hovering");
        try {
          video.pause();
          video.currentTime = 0;
          video.muted = true;
        } catch (e) {}
      });

      video.addEventListener("loadeddata", function () {
        shell.classList.add("preview-ready");
        try {
          const audioEnabled = isPreviewAudioEnabled();
          video.muted = !audioEnabled;
          video.volume = audioEnabled ? 0.6 : 0.0;
        } catch (e) {}
      });

      video.addEventListener("error", function () {
        shell.classList.remove("preview-ready");
        shell.classList.remove("is-hovering");
        try {
          video.pause();
        } catch (e) {}
        try {
          video.removeAttribute("src");
          video.load();
          delete video.dataset.previewLoaded;
          delete video.dataset.previewActiveSrc;
        } catch (e) {}
      });
    });
  }

  function tick() {
    attachVideoEndListener();
    attachFullscreenHandlers();
    attachPreviewHover();
    syncReviewPlaybackLine();
  }

  setInterval(tick, 500);
})();
