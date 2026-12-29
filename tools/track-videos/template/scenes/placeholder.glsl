// The flat cover, fitted to the frame. Delete this once the video has a look of its own.
uniform sampler2D tCover;
vec3 scene(vec2 p){
  p = (p - uCam.xy) / uCam.z / min(uAR, 1.);
  float inside = step(max(abs(p.x), abs(p.y)), 1.);
  return texture(tCover, vec2(p.x, -p.y) * .5 + .5).rgb * inside;
}
