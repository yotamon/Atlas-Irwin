// Atlas Irwin print craft. Included by AtlasLook; needs trackvideo's AUDIO_GLSL before it.
// Conventions: q is a position on the thing being drawn, w the size of one pixel in q's units.
#define PI 3.14159265
uniform sampler2D tInk,tInk2,tPaper; uniform vec3 INK,PAPER; uniform vec3 C[6];

float hash1(float n){return fract(sin(n*127.1+3.7)*43758.5453);}
float hash2(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
mat2 turn(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
// Crisp filled shape from a signed distance (negative inside).
float fill(float d,float w){return 1.-smoothstep(-w,w,d);}
float line(float d,float half_,float w){return fill(abs(d)-half_,w);}

// How much ink lands on this pixel for a tone from 0 (paper) to 1 (solid).
// Marks stay glued to q but always print at about the same size on screen, whatever the zoom.
float inkWith(sampler2D tile,vec2 q,float w,float tone){
  float l=log2(max(w,1e-7))+.5,f=floor(l),far=smoothstep(.55,1.,l-f);
  vec2 u=q/exp2(f)*.55/1024.;
  float r=mix(textureLod(tile,u,0.).r,textureLod(tile,u*.5,0.).r,far);
  float t=clamp(tone,0.,1.);
  return t<=0.?0.:t>=1.?1.:smoothstep(-.09,.09,t*1.1-.05-r);
}
float ink(vec2 q,float w,float tone){return inkWith(tInk,q,w,tone);}    // the look's main technique
float ink2(vec2 q,float w,float tone){return inkWith(tInk2,q,w,tone);}  // its second technique, if any
// Lay ink of colour c over what is there. Darkens like real overprinting when amount is the overprint share.
vec3 print_(vec3 under,vec3 c,float cover,float overprint){return mix(under,mix(c,under*c,overprint),cover);}
