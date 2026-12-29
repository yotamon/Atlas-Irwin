#version 330
in vec2 vP; out vec4 O;
uniform float uT,uB,uS,uK,uM,uH,uE,uFr,uKc; uniform vec4 uCam,uP; uniform vec3 C[8]; uniform float uAR;
uniform sampler2D tSpec,tEnv,tCqt,tCity,tCov;
#define INK C[0]
#define PAPER C[1]
#define PI 3.14159265
float h1(float n){return fract(sin(n*127.1)*43758.5453);}
float h2(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+vec2(1,1)),f.x),f.y);}
mat2 R(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
float fillw(float d,float w){return 1.-smoothstep(-w,w,d);}
float fill(float d){float w=fwidth(d)*.75+1e-5;return 1.-smoothstep(-w,w,d);}
vec3 pal(float i){return C[2+int(mod(i+600.,6.))];}
vec4 env(float back){return texelFetch(tEnv,ivec2(0,int(max(uFr-back*24.,0.))),0);}
float spec(float x,float back){return texture(tSpec,vec2(clamp(x,.01,.99),(max(uFr-back*24.,0.)+.5)/float(textureSize(tSpec,0).y))).r;}
float cqt(int i,float back){float n=float(textureSize(tCqt,0).y),x=(float(i)+.5)/36.,y=max(uFr-back*24.,0.)+.5;return max(texture(tCqt,vec2(x,y/n)).r,max(texture(tCqt,vec2(x,(y-1.8)/n)).r,texture(tCqt,vec2(x,(y+1.8*step(2.,back*24.))/n)).r));}
vec2 cam(vec2 p){return R(uCam.w)*p/uCam.z+uCam.xy;}
// printed speckle: shade towards ink by amount a with stipple dots
vec3 stip(vec3 c,vec2 q,float a){float n=h2(floor(q*260.*uS));return mix(c,c*.42,step(n,clamp(a,0.,1.)*.75)*.8);}
vec3 stipT(vec3 c,vec3 d,vec2 q,float a){float n=h2(floor(q*230.*uS)+7.);return mix(c,d,step(n,clamp(a,0.,1.)));}
float sdSeg(vec2 p,vec2 a,vec2 b){vec2 pa=p-a,ba=b-a;return length(pa-ba*clamp(dot(pa,ba)/dot(ba,ba),0.,1.));}
float note(vec2 p,float k){ // eighth or beamed note, unit about 1 tall
  vec2 q=R(.35)*(p-vec2(0,-.42));float d=(length(q*vec2(1.,1.45))-.2)*.75;
  if(k<.5){d=min(d,sdSeg(p,vec2(.17,-.38),vec2(.17,.5))-.035);d=min(d,sdSeg(p,vec2(.17,.48),vec2(.42,.18))-.05);}
  else{vec2 q2=R(.35)*(p-vec2(.62,-.36));d=min(d,(length(q2*vec2(1.,1.45))-.2)*.75);
    d=min(d,sdSeg(p,vec2(.17,-.38),vec2(.17,.45))-.035);d=min(d,sdSeg(p,vec2(.79,-.32),vec2(.79,.53))-.035);d=min(d,sdSeg(p,vec2(.17,.45),vec2(.79,.53))-.07);}
  return d;}
vec3 stars(vec3 c,vec2 q,float dens){float pw=.75*length(vec2(dFdx(q.x),dFdy(q.x)));for(int k=0;k<2;k++){float s=k==0?5.:11.;vec2 g=floor(q*s),f=fract(q*s)-.5;float r=h2(g+float(k)*31.);
  if(r>1.-dens){vec2 o=(vec2(h2(g+3.),h2(g+9.))-.5)*.6;float z=.035+.07*h2(g+5.)*(.6+.8*uH*h2(g+1.));float d=length(f-o)-z;
   if(k==0&&r>1.-dens*.3){vec2 e=abs(f-o);float ar=.17+.07*uH*h2(g);d=max(sqrt(e.x*e.y)*2.2-.035*(1.-length(e)/ar),length(e)-ar);}
   c=mix(c,h2(g+2.)>.8?pal(floor(r*60.)):PAPER,fillw(d,pw*s));}}return c;}
vec3 lanes(float s,float n,float sh,float inkw){float x=s*n;float i=floor(x);float f=fract(x);vec3 c=pal(i+sh);float w=fwidth(x)*.8+1e-4;float e=min(f,1.-f);return mix(INK,c,smoothstep(inkw,inkw+w,e));}
vec3 notes(vec3 c,vec2 q,float up,float dens,float sz){vec2 u=q;float pw=.75*length(vec2(dFdx(q.x),dFdy(q.x)))+1e-4;u.y-=up;vec2 g=floor(u/sz);for(int j=-1;j<=0;j++)for(int i=-1;i<=0;i++){vec2 k=g+vec2(i,j)+step(.5,fract(u/sz));float r=h2(k*1.7+11.);if(r<dens){vec2 o=(k+.0)*sz+(vec2(h2(k+4.),h2(k+8.))-.5)*sz*.45;float s=sz*(.22+.2*h2(k+2.))*(1.+.18*uK);vec2 l=R(.35*sin(uT*1.3+r*90.))*(u-o)/s;
  float d=note(l,step(.55,h2(k+6.)))*s;c=mix(c,r<dens*.65?PAPER:pal(floor(r*900.)),fillw(d,pw));}}return c;}
float stepv(float b,float ago){float hit=0.;for(int i=0;i<3;i++)hit=max(hit,spec(b,max(ago-.03*float(i),0.)));float lo=min(spec(b,ago+.05),spec(b,ago+.09));return clamp((hit-lo)*3.4-.12,0.,1.);}
void main(){vec2 p=vP;vec3 col=vec3(0);
