importScripts("./map-engine.js");

self.onmessage = ({ data }) => {
    const surface = new OffscreenCanvas(1, 1);
    const world = MapEngine.renderWorld(data, surface);
    const layer = surface.transferToImageBitmap();
    // A new pixel density needs only a new bitmap. The iframe already has the mesh.
    self.postMessage(data.geometry ? { layer } : { ...world, layer }, [layer]);
};
