// The flat cover, fitted to the frame. Delete this once the video has a look of its own.
in vec2 vP; out vec4 O; uniform sampler2D tCover;
void main(){
  vec2 p = (vP - uCam.xy) / uCam.z / min(uAR, 1.);
  float inside = step(max(abs(p.x), abs(p.y)), 1.);
  O = vec4(texture(tCover, vec2(p.x, -p.y) * .5 + .5).rgb * inside, 1);
}
