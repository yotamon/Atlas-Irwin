#version 330
in vec2 vP;out vec4 O;uniform sampler2D tA,tB,tTxt,tPap;uniform float uMix,uAR,uSeed,uFade;uniform vec2 uWin;
float h2(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
void main(){vec2 p=vP,uv=vec2(p.x/uAR,p.y)*.5+.5;vec3 c=mix(texture(tB,uv).rgb,texture(tA,uv).rgb,smoothstep(0.,1.,uMix));vec3 pt=texture(tPap,uv*vec2(.5625,1.)).rgb;
 c*=1.+.03*(pt.g-.5)*2.;c+=(h2(gl_FragCoord.xy+uSeed)-.5)*.012;
 vec2 d=abs(p)-uWin;float i=max(d.x,d.y);vec3 pp=vec3(.878,.870,.850)*(.985+.03*(pt.g-.5)*2.);pp=mix(pp,vec3(.66,.655,.64),pt.r*.7);
 vec2 g=max(min(uWin,vec2(3.))-.495,0.);vec2 sg=p.y>0.?vec2(0,1):vec2(0,-1);vec2 tp=p-g*sg;float tx=texture(tTxt,vec2(tp.x/uAR,-tp.y)*.5+.5).r*step(abs(tp.y),1.);pp=mix(pp,vec3(.05,.045,.05),tx);c=mix(c,vec3(.045,.04,.045),smoothstep(-.0012,.0,i));c=mix(c,pp,smoothstep(.0075,.0087,i));O=vec4(mix(vec3(.05,.045,.05),c,uFade),1);}
