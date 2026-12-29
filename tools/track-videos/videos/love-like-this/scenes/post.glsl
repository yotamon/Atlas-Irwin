#version 330
in vec2 vP;out vec4 O;uniform sampler2D tA,tB,tTxt,tPap;uniform float uMix,uFrame,uKind,uAR,uT,uTxt,uK,uFade,uSeed;
vec3 PAP=vec3(.878,.870,.850);
float h2(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
void main(){vec2 p=vP;vec2 res=vec2(textureSize(tA,0));
 float Z=mix(1.42,1.,uFrame);vec2 f=p/Z; // frame coordinates
 vec2 win=vec2(uAR*.880,.715);float inset=max(abs(f.x)-win.x,abs(f.y)-win.y);
 vec2 sp=p; if(uFrame>0.){sp=mix(p,f*1.13,uFrame);} vec2 uv=vec2(sp.x/uAR,sp.y)*.5+.5;
 float m=0.;if(uMix>0.){float x=uMix;if(uKind<1.5){float s=fract((uv.x*.9+uv.y*.25)*7.);float d=x*1.6-(uv.x*.6);m=smoothstep(0.,.012,clamp(d,0.,1.)-s*.999);if(x>=1.)m=1.;}
  else if(uKind<2.5){float r=length(sp)-x*2.15-.05*sin(atan(sp.y,sp.x)*7.+uT*3.)*x;m=smoothstep(.006,-.006,r);}
  else{float y=sp.y+.10*sin(sp.x*3.+uT*4.);m=smoothstep(-.005,.005,-(y+1.15-2.3*(x)) );}}
 vec3 c=mix(texture(tB,uv).rgb,texture(tA,uv).rgb,m);
 if(uMix>0.&&uMix<1.&&uKind>1.5){float e=0.;}
 vec3 pt=texture(tPap,p*vec2(.5,-.5)/vec2(uAR,1.)+.5).rgb;
 float g=(h2(gl_FragCoord.xy+uSeed)-.5);c*=1.+.045*(pt.g-.5)*2.;c+=g*.018;
 if(uFrame>0.){vec3 pp=PAP*(.985+.03*(pt.g-.5)*2.);pp=mix(pp,vec3(.66,.655,.64),pt.r*.75);vec2 tuv=vec2(f.x/uAR,-f.y)*.5+.5;float tx=texture(tTxt,tuv).r*uTxt;if(inset>0.){pp=mix(pp,vec3(.075,.068,.066),tx);}
  c=mix(c,pp,smoothstep(-.002,.002,inset-.014));c=mix(c,vec3(.06,.055,.055),smoothstep(.0015,-.0015,abs(inset-.006)-.009));}
 O=vec4(mix(vec3(.05,.045,.05),c,uFade),1);}
