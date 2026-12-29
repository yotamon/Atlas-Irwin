vec2 q=cam(p);col=mix(C[7]*.45,INK*1.2,smoothstep(-.2,1.1,q.y));col=stars(col,q,.4);
{vec2 b=q-vec2(0,.36);float r=length(b);float R0=.50+.03*uK;float st=smoothstep(.0,.02,abs(fract(b.y*9.-uT*.25)-.5)-.10-.28*smoothstep(.2,-.5,b.y));vec3 sc=mix(C[2],C[4],step(.5,h2(floor(q*230.*uS)))*smoothstep(-.3,.6,b.y)+.0);col=mix(col,INK,fill(r-R0-.02));if(r<R0)col=mix(INK,sc,st);
 for(int i=0;i<3;i++){float rr=R0+.12+.13*float(i)+.05*env(.12*float(i+1)).x;col=mix(col,pal(float(i)+1.),fill(abs(r-rr)-.012-.02*env(.12*float(i+1)).x));}}
float mv=fract(uB*.5);float ax=abs(q.x);
for(int i=0;i<20;i++){float z=(float(i)+1.-mv)/20.;float per=1./(.30+z*1.9);float yb=.02-per*.36;float back=z*2.6;float X=ax*(.35+z*1.5);if(X>1.6&&i>12)continue;
 float hh=0.;if(uP.z>0.){for(int k=0;k<12;k++)hh+=(1./12.)*spec(clamp((X+(mod(float(k),3.)-1.)*.06)*.55,0.,1.),back+.07*float(k));hh*=1.-.45*uP.z;} // calm: ridges swell slowly instead of flickering
 else for(int k=-2;k<=2;k++)hh+=.2*spec(clamp((X+float(k)*.045)*.55,0.,1.),back+.03*float(k));hh=hh*(.10+.30*smoothstep(0.,.5,X))*per*.52*uP.x;hh+=.02*sin(q.x*9.*(1.+z)+uT+float(i));float y=yb+hh;float id=float(i)+floor(uB*.5);
 if(q.y<y){float dd=y-q.y;vec3 f=uP.y<.5?(mod(id,2.)<1.?PAPER:INK*1.2):mix(INK*1.15,pal(id),.92);vec3 ln=uP.y<.5?(mod(id,2.)<1.?INK:PAPER):INK;col=mix(ln,stip(f,q,.10+.45*smoothstep(0.,.22*per,dd)*uP.y),smoothstep(.007*per,.012*per+.002,dd));break;}}
