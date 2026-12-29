vec2 q=cam(p);float hor=-.60;
col=mix(vec3(.16,.05,.30),vec3(.42,.10,.44),smoothstep(.9,-.6,q.y));col=stip(col,q,.25);
vec2 par=q*.92+uCam.xy*.08;col=stars(col,par,.34);
// op-art aura
{vec2 b=q-vec2(0,.05);float a=atan(b.x,b.y);float r=.98+.10*sin(a*3.+uT*.35)+.05*cos(a*5.-uT*.5)+.05*uK;float m=fill(length(b*vec2(.92,1.))-r);
 float y=q.y+.022*sin(q.x*11.+uT*1.6)+.012*sin(q.x*23.-uT*1.1)*(1.+2.*uM);y+=.03*uK*exp(-abs(q.x)*2.)*sin(q.y*9.);float s=abs(fract(y*19.)-.5)*2.;float w=fwidth(y*19.)*1.6;
 vec3 lt=stipT(PAPER,vec3(.36,.18,.55),q,smoothstep(.15,.95,length(b)));vec3 z=mix(INK,lt,smoothstep(.5-w,.5+w,s));col=mix(col,z,m);}
// ribbons from both sides
{float x=abs(q.x)-.21;if(x>0.){float u=x/1.6;float yc=.18+1.02*pow(u,.78)+.05*sin(x*4.2-uT*1.9+step(0.,q.x)*1.3)*u*1.6;float w=.05+.62*pow(u,1.35)+.05*uK*u;
 float sl=1.02*.78*pow(max(u,.02),-.22)/1.6;float s=(q.y-yc)/w/sqrt(1.+min(sl*sl,4.)*.25)+.5;s+=.05*sin(x*7.-uT*3.)*u;
 if(s>0.&&s<1.){vec3 r=lanes(s,7.,0.,.035);float fl=smoothstep(.35,.5,sin(x*9.-uT*5.+floor(s*7.)*2.1));r=stip(r,q,.12+.25*fl*(.4+uM));col=r;}
 else{float o=min(abs(s),abs(s-1.))*w;col=mix(INK,col,smoothstep(.004,.007,o));}}}
col=notes(col,q+vec2(.08*sin(q.y*3.+uT),0),uT*.14,.34,.42);
// clouds
{float d=9.;for(int j=0;j<4;j++){float fj=float(j);vec2 c0=vec2(1.98-.33*fj,-.62-.10*fj+.012*sin(uT*1.1+fj*2.)+.03*env(.06*fj).x);float rr=.70-.13*fj;vec2 z=vec2(abs(q.x),q.y);d=min(d,length(z-c0)-rr);}
 for(int i=0;i<6;i++){float o=.105*float(i);float dd=d+o;vec3 cc=i==0?vec3(.80,.18,.55):i==1?C[2]:i==2?vec3(.16,.33,.68):i==3?C[3]:i==4?C[4]:vec3(.10,.36,.42);col=mix(col,stip(cc,q,.10+.35*smoothstep(-.10,-.02,dd)*step(dd,0.)*.6),fill(dd));}}
// striped sea
if(q.y<hor+.02){float h=hor-q.y;float z=1./(h+.035);float wv=.55*exp(-q.x*q.x*1.6)*sin(q.x*5.*(1.+.2*sin(uT*.4))-uT*2.2)*(.5+1.1*uK);wv+=.25*sin(q.x*2.3+uT*1.3);float v=log(h+.05)*9.+wv*smoothstep(0.,.18,h)+uT*.0-uB*.5;
 float s=abs(fract(v)-.5)*2.;float w=min(fwidth(v)*1.8,.6);vec3 g=mix(INK,PAPER,smoothstep(.5-w,.5+w,s));col=mix(col,g,fill(q.y-hor));}
// the city itself
{vec2 b=vec2(q.x,q.y+.80);b.y/=1.+.016*uK;b.x+=.012*sin(uT*.8)*b.y*b.y;b.x*=1.+.006*uK;vec2 px=vec2(b.x/.00092+1180.+0.,1970.-b.y/.00092);
 vec2 k[9];float kr[9];k[0]=vec2(643,1749);kr[0]=40.;k[1]=vec2(783,1746);kr[1]=39.;k[2]=vec2(946,1727);kr[2]=50.;k[3]=vec2(1561,1164);kr[3]=45.;k[4]=vec2(977,950);kr[4]=22.;
 for(int i=0;i<5;i++){vec2 d=px-k[i];if(length(d)<kr[i]){float a=(i==3||i==2)?2.2*(uE-.5)+.5*sin(uB*PI*.5):.9*sin(uB*PI*.5+float(i)*1.7)+.4*uK;px=k[i]+R(a)*d;}}
 vec4 t=texture(tCity,px/vec2(2360,1990));vec3 tc=t.rgb;float lum=min(tc.r,min(tc.g,tc.b));
 float lane=floor((px.y*.8+px.x*.35)/95.);float on=smoothstep(.55,.95,spec(fract(lane*.0833+.04),0.));float keyw=smoothstep(.80,.90,lum);
 tc=mix(tc,pal(lane)*(.35+.65*lum)+.12,keyw*on*uP.x);
 vec2 gd=px-vec2(1100,787);float gl=fill(length(gd)-86.);tc+=gl*vec3(.35,.28,.10)*uK*smoothstep(1.2,1.5,tc.r/(tc.b+.01));
 vec2 rd=px-vec2(1321,1691);tc=mix(tc,tc*1.25+vec3(.12,.02,.02),step(length(rd),75.)*uK*step(tc.b*1.3,tc.r));
 float in_=step(0.,px.x)*step(px.x,2360.)*step(0.,px.y)*step(px.y,1990.);col=mix(col,tc,t.a*in_);}
