"use strict";

const video = document.querySelector("#feed");
const panel = document.querySelector("#panel");
const status = document.querySelector("#status");
const play = document.querySelector("#play");
const form = document.querySelector("#pair");
const code = document.querySelector("#code");
const refresh = document.querySelector("#refresh");
const pairSafari = document.querySelector("#pair-safari");

let peer, lease, generation = 0, retry = 0, timer, heartbeat, watchdog;
let pairing = false, lastFrame = 0, watchFrameID;
let pausedByPage = false;
let safariPairing = false;

function message(text, controls = "") {
  panel.hidden = false;
  status.textContent = text;
  play.hidden = controls !== "play";
  form.hidden = controls !== "pair";
  refresh.hidden = controls !== "refresh";
  pairSafari.hidden = controls !== "safari";
}

async function api(path, data, keepalive = false) {
  const options = { cache: "no-store", credentials: "same-origin", keepalive };
  if (data !== undefined) {
    options.method = "POST";
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(data);
  }
  if (keepalive) return fetch("/api/" + path, options);
  const controller = new AbortController();
  options.signal = controller.signal;
  const deadline = setTimeout(() => controller.abort(), 6000);
  try {
    return await fetch("/api/" + path, options);
  } finally {
    clearTimeout(deadline);
  }
}

function reset() {
  generation += 1;
  clearTimeout(timer);
  clearInterval(heartbeat);
  clearInterval(watchdog);
  if (watchFrameID !== undefined) video.cancelVideoFrameCallback(watchFrameID);
  watchFrameID = undefined;
  if (peer) peer.close();
  if (lease) api("leave", { lease }, true).catch(() => {});
  peer = lease = undefined;
  video.pause();
  video.srcObject = null;
  video.hidden = true;
  lastFrame = 0;
}

function schedule(ms) {
  clearTimeout(timer);
  if (!pausedByPage && !document.hidden && !pairing) timer = setTimeout(connect, ms);
}

function disconnected(current, text = "Connection lost. Reconnecting…") {
  if (generation !== current) return;
  reset();
  message(text);
  schedule(Math.min(10000, 500 * 2 ** Math.min(retry++, 5)));
}

async function tryPlay(current) {
  video.hidden = false;
  try {
    await video.play();
    if (generation === current) {
      message("Waiting for live picture…");
      if (lastFrame) showLive();
    }
  } catch {
    if (generation === current) message("Ready to watch.", "play");
  }
}

function showLive() {
  video.hidden = false;
  panel.hidden = true;
}

function monitorFrames(current) {
  let progress = 0;
  const started = performance.now();
  if (typeof video.requestVideoFrameCallback === "function") {
    const frameArrived = () => {
      if (generation !== current) return;
      lastFrame = performance.now();
      if (!video.paused) showLive();
      watchFrameID = video.requestVideoFrameCallback(frameArrived);
    };
    watchFrameID = video.requestVideoFrameCallback(frameArrived);
  }
  watchdog = setInterval(() => {
    if (generation !== current || play.hidden === false || video.paused) return;
    if (!video.requestVideoFrameCallback) {
      const count = video.getVideoPlaybackQuality().totalVideoFrames;
      if (count > progress) {
        progress = count;
        lastFrame = performance.now();
        showLive();
      }
    }
    if (performance.now() - (lastFrame || started) > 4000) disconnected(current);
  }, 650);
}

function waitForIce(connection) {
  if (connection.iceGatheringState === "complete") return Promise.resolve();
  return new Promise((resolve) => {
    const finish = () => {
      clearTimeout(deadline);
      connection.removeEventListener("icegatheringstatechange", changed);
      resolve();
    };
    const changed = () => { if (connection.iceGatheringState === "complete") finish(); };
    const deadline = setTimeout(finish, 3200);
    connection.addEventListener("icegatheringstatechange", changed);
    changed();
  });
}

async function connect() {
  if (document.hidden || pausedByPage || pairing) return;
  reset();
  const current = generation;
  let statusResponse;
  try {
    statusResponse = await api("state");
    if (current !== generation) return;
    if (statusResponse.status === 401) {
      if (!safariPairing && !navigator.standalone && !matchMedia("(display-mode: standalone)").matches) {
        message("In Safari, use Share → Add to Home Screen. Open the icon to pair with your PC.", "safari");
      } else {
        message("On your PC, open Phone setup and choose Start pairing.", "pair");
      }
      return;
    }
    if (!statusResponse.ok) throw new Error("Viewer unavailable");
    const result = await statusResponse.json();
    if (current !== generation) return;
    if (result.state === "waiting") {
      message("Waiting for you to press Start on your PC.");
      schedule(2200);
      return;
    }
    if (typeof RTCPeerConnection !== "function" || typeof MediaStream !== "function") {
      message("This browser cannot play the live feed. Open Personal Cam in Safari on your iPhone.", "refresh");
      return;
    }
    message("Connecting to the live feed…");
    const connection = new RTCPeerConnection({ iceServers: [], bundlePolicy: "max-bundle" });
    peer = connection;
    connection.addTransceiver("video", { direction: "recvonly" });
    connection.addTransceiver("audio", { direction: "recvonly" });
    const stream = new MediaStream();
    connection.ontrack = ({ track }) => {
      if (current !== generation) return;
      stream.addTrack(track);
      track.onended = () => disconnected(current);
    };
    connection.onconnectionstatechange = () => {
      if (current !== generation) return;
      if (["failed", "closed", "disconnected"].includes(connection.connectionState)) disconnected(current);
      if (connection.connectionState === "connected") {
        retry = 0;
        video.srcObject = stream;
        monitorFrames(current);
        tryPlay(current);
      }
    };
    await connection.setLocalDescription(await connection.createOffer());
    await waitForIce(connection);
    if (current !== generation) return;
    const { type, sdp } = connection.localDescription;
    const response = await api("offer", { type, sdp });
    if (response.status === 409) {
      disconnected(current, "The feed is open on another screen. Retrying…");
      return;
    }
    if (!response.ok) throw new Error("Offer declined");
    const answer = await response.json();
    if (current !== generation) {
      api("leave", { lease: answer.lease }, true).catch(() => {});
      return;
    }
    lease = answer.lease;
    await connection.setRemoteDescription({ type: answer.type, sdp: answer.sdp });
    if (current !== generation) return;
    const connectionDeadline = performance.now() + 9000;
    heartbeat = setInterval(async () => {
      if (current !== generation) return;
      if (connection.connectionState !== "connected" && performance.now() > connectionDeadline) {
        disconnected(current);
        return;
      }
      try {
        const live = await api("heartbeat", { lease });
        if (!live.ok) disconnected(current);
      } catch {
        disconnected(current);
      }
    }, 1800);
  } catch {
    disconnected(current, statusResponse ? "Could not start the feed. Retrying…" : "PC unavailable. Reconnecting…");
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (pairing) return;
  const value = code.value;
  code.value = "";
  pairing = true;
  try {
    const response = await api("pair", { code: value });
    if (response.status !== 202) {
      message("Code rejected. Check the PC for a current pairing code.", "pair");
      return;
    }
    message("Approve this phone on your PC.");
    const deadline = performance.now() + 125000;
    while (!pausedByPage && performance.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      const finish = await api("finish", {});
      if (finish.ok && finish.status === 200) {
        pairing = false;
        connect();
        return;
      }
      if (finish.status !== 202) break;
    }
    message("Pairing expired. Start pairing again on your PC.", "pair");
  } catch {
    message("Could not pair. Check the PC and try again.", "pair");
  } finally {
    pairing = false;
  }
});

play.addEventListener("click", () => tryPlay(generation));
refresh.addEventListener("click", connect);
pairSafari.addEventListener("click", () => { safariPairing = true; connect(); });
document.addEventListener("visibilitychange", () => {
  if (document.hidden) reset();
  else if (!pausedByPage) connect();
});
window.addEventListener("pagehide", () => { pausedByPage = true; reset(); });
window.addEventListener("pageshow", (event) => {
  pausedByPage = false;
  if (event.persisted) connect();
});
window.addEventListener("online", connect);
window.addEventListener("offline", () => disconnected(generation));
connect();
