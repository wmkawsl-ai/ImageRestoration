"""Pick one donor per full-frame tile, reject severe low-resolution deformations.
Zoom donor choices are recorded separately following visual review, no mask input."""
from transfer import *
def config():
    reg=read(R/'registration.json')['fields']
    rules={'key':['whole',81723,1.0],'eye':['eye',81723,.98],'leftEye':['eye',81723,.98],
        'chain':['chain',56983,1.0],'lowChain':['chain',56983,1.0],'hair':['hair',81723,.96],
        'leftHair':['hair',81723,.94],'bow':['bow',56983,.86]}
    scores={}
    for k in boxes:
        if not k.startswith('tile'):continue
        base=square(im(src(k)/'base.png'));orig=line(src(k)/'base-line.png')
        details={}
        for seed in seeds:
            t=reg[k][str(seed)]
            image=im(src(k)/f'{seed}-aligned.png')
            cols=np.abs(sm(base,5)-sm(image,5)).mean()
            z=line(src(k)/f'{seed}-line.png')
            miss=float(np.sum(z*(1-p8.expand(orig,7)))/(np.sum(z)+.01))
            details[seed]=float(cols+miss*12+t['reverse_error50_95'][1]+t['mag50_95_99'][1]*.2)
        rules[k]=['field',min(details,key=details.get),1.]
        scores[k]=details
    save(R/'selection.json',rules);save(R/'tile-scores.json',scores)
if __name__=='__main__':config()
