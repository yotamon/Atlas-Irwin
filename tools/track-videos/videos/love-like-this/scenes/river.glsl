vec2 q=cam(p);col=mix(INK*1.3,C[7]*.42,smoothstep(1.2,-1.2,q.y+.4*sin(q.x)));col=stars(col,q*.8+vec2(uT*.02,0),.4);
for(int k=0;k<3;k++){float fk=float(k);float dir=k==1?-1.:1.;vec2 z=R(uP.x+(fk-1.)*uP.y)*q;float ph=uT*(.55+.12*fk)*dir;
 float yc=(fk-1.)*uP.z+.30*sin(z.x*1.25+ph+fk*2.1)+.13*sin(z.x*2.7-ph*1.5+fk);float dy=.30*1.25*cos(z.x*1.25+ph+fk*2.1)+.13*2.7*cos(z.x*2.7-ph*1.5+fk);
 float w=(.34+.10*sin(z.x*1.1-ph*.8+fk*4.))*(1.+.22*uK)*uP.w;float s=(z.y-yc)/(w*sqrt(1.+dy*dy*.7))+.5;
 float sh=abs(s-.5)-.5;col=mix(col,INK,fill((sh*w-.012)));
 if(s>0.&&s<1.){float li=floor(s*7.);float wob=.30*(spec(fract(li/7.+.07),abs(z.x-1.)*.18)-.35);float s2=clamp(s+wob*.10*sin(PI*fract(s*7.)),0.,.999);
  vec3 r=lanes(s2,7.,fk*2.,.05);float st=sin(z.x*16.-uT*6.*dir+li*2.);r=mix(r,INK,.9*smoothstep(.0,.06,.03-abs(fract(s*7.)-.5-.16*st*.4))*step(.5,fract(li*.5+.3)));r=stip(r,z,.10+.30*smoothstep(.6,1.,s));col=r;}}
col=notes(col,q+vec2(uT*.10,0),uT*.09,.30,.55);
