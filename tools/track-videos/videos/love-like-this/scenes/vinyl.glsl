vec2 q=cam(p);float a0=atan(q.y,q.x);float r=length(q);
float rays=uP.x;float s=a0/(2.*PI)*rays+uT*.12*uP.y+.18*sin(r*5.-uT*1.5);vec3 bg=pal(floor(s)*1.);float e=min(fract(s),1.-fract(s))*r*6.28/rays;bg=stip(bg,q,.10+.35*smoothstep(1.,.75,r)+.12*fract(s));bg=mix(INK,bg,smoothstep(.008,.013,e));
if(uP.z>.5){float z=abs(fract(q.y*9.+.35*sin(q.x*4.+uT*1.4)*(1.+uM))-.5)*2.;float w=fwidth(q.y*9.)*2.;bg=mix(INK,PAPER,smoothstep(.5-w,.5+w,z));}
col=bg;float R0=.86+.03*uK;col=mix(col,INK,fill(r-R0-.02));
if(r<R0){float an=a0-uB*PI*.25;float gr=(r-.33)/(R0-.33);vec3 v=INK*1.15;
 if(gr>0.){float back=(1.-gr)*2.2;float ang=abs(fract(an/(2.*PI)*3.)-.5)*2.;float sp=spec(ang,back);float g=gr*20.+1.3*(sp-.3);float f=abs(fract(g)-.5)*2.;float w=fwidth(g)*1.6;float ln=smoothstep(.62-w,.62+w,f+.32*sp-.1);
  vec3 lc=mix(PAPER,pal(floor(g*.34)),step(.5,sp));v=mix(v,lc,ln*(.30+.70*smoothstep(.15,.6,sp)));
  float sh=pow(abs(cos(a0-.7)),24.);v+=sh*.16*step(.5,h2(floor(q*200.)));}
 else{vec2 l=R(uB*PI*.25)*q/.33;float ar=1.;vec2 uv=uP.w>.5?vec2(.5+l.x*.33,.5-l.y*.33):vec2(.5+l.x*.33,.52-l.y*.33);v=texture(tCov,uv).rgb;v=mix(v,INK,fill(abs(r-.325)-.008));v=mix(v,PAPER,fill(r-.022));v=mix(v,INK,fill(abs(r-.024)-.004));}
 col=v;}
