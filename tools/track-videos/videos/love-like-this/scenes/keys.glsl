vec2 q=cam(p);float ky=-.38;float x=(q.x/1.95*.5+.5);float hs=1.;
col=mix(C[7]*.35,INK*1.2,smoothstep(-.4,1.,q.y));col=stars(col,q,.25);
float W=14.;float wx=x*W;int wi=int(floor(wx));int sem[7]=int[7](0,2,4,5,7,9,11);
if(q.y>ky-.02){float h=q.y-ky;float back=h*1.6;float sway=.035*sin(h*5.-uT*1.6)*h;float xx=x+sway;
 for(int i=0;i<24;i++){int o=i/12,s=i-12*o;float c=0.;float hw=.026;int wk=0;bool bl=(s==1||s==3||s==6||s==8||s==10);for(int j=0;j<7;j++)if(sem[j]<=s)wk=j;c=(float(o*7+wk)+(bl?1.:.5))/W;
  float d=abs(xx-c);if(d<.04){float a=max(cqt(i,back),cqt(i+12,back)*.0);hw=(bl?.012:.024)*smoothstep(.06,.45,a);if(hw<.0015)continue;float g=fillw((d-hw)*3.9,.0035);vec3 r=pal(float(s*5+o));r=stip(r,q,.12+.5*smoothstep(hw*.2,hw,xx-c));col=mix(col,INK,fillw((d-hw-.004)*3.9,.0035));col=mix(col,r,g);}}
}
if(q.y<ky){float h=(ky-q.y);col=PAPER;vec3 k=PAPER;if(wi>=0&&wi<14){int s=sem[wi%7]+12*(wi/7);float a=smoothstep(.15,.7,cqt(s,0.));float f=fract(wx);k=stip(PAPER,q,.04+.22*smoothstep(.75,1.,f));k=mix(k,pal(float((s%12)*5+s/12)),a*step(h,.60));k=stip(k,q,.25*a);
  float e=min(f,1.-f)/W*3.9;k=mix(INK,k,smoothstep(.006,.010,e));k=mix(k,INK,fill(abs(h-.60+.02*a)-.006));if(h>.60-.02*a)k=mix(k,stip(C[1]*.75,q,.4),1.);}
 col=k;
 float bx=wx-.5;int b=int(floor(bx));float f=fract(bx)-.5;int m=((b%7)+7)%7;if(b>=0&&b<13&&m!=2&&m!=6){int s=sem[m]+1+12*(b/7);float a=smoothstep(.15,.7,cqt(s,0.));float L=.36-.015*a;vec2 bd=abs(vec2(f,h-L*.5))-vec2(.29,L*.5);float d=max(bd.x/W*3.9,bd.y);col=mix(col,INK,fill(d));vec3 t=mix(INK*1.9,pal(float((s%12)*5+s/12)),a);float di=max((abs(f)-.20)/W*3.9,max(h-L+.05,-h));col=mix(col,stip(t,q,.3),fill(di));}
 col=mix(col,INK,fill(h-.018));col=mix(col,C[2],fill(abs(h-.012)-.005));}
