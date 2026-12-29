vec2 q=cam(p);vec2 z=q;z.y+=.12;z.x=abs(z.x);z.y=z.y*1.02+.42;z/=1.05;
float d; if(z.y+z.x>1.)d=sqrt(dot(z-vec2(.25,.75),z-vec2(.25,.75)))-sqrt(2.)/4.;else{vec2 a=z-vec2(0,1);float b=max(z.x+z.y,0.)*.5;d=sqrt(min(dot(a,a),dot(z-b,z-b)))*sign(z.x-z.y);}
d-=.05*uK;float r=d*7.5-uB*uP.x;float i=floor(r);float f=fract(r);float back=max(d+.45,0.)*1.1;vec4 e=env(back);
float th=.30+.52*e.x+.15*e.y;float w=fwidth(r)*1.2;float m=smoothstep(th*.5+w,th*.5-w,abs(f-.5));
vec3 bg=uP.y<.5?PAPER:INK;vec3 fg=uP.y<.5?INK:PAPER;
if(uP.z>.5){fg=pal(i);bg=INK;}
col=mix(bg,fg,m);col=stip(col,q,.08+.10*uP.z);
float hd=d+.44-.06*uK;if(uP.w>.5){col=mix(col,INK,fill(d+.20-.05*uK));vec3 hc=C[2];hc=stip(hc,q,.55*smoothstep(-.1,.9,-q.y+q.x*.5+.1));col=mix(col,hc,fill(d+.225-.05*uK));
 float hl=length((q-vec2(-.20,.21))*R(.6)*vec2(1.,2.2))-.07;col=mix(col,PAPER,fill(hl)*step(d,-.24));}
