function paper_figures
% Run paper_figures from 05_code. MATLAB R2020a or later.
root = fileparts(fileparts(mfilename('fullpath')));
out = fullfile(root,'06_results','paper_figures');
if ~isfolder(out), mkdir(out); end
loadCSV = @(path) readtable(fullfile(root,path),'VariableNamingRule','preserve','TextType','string','Encoding','UTF-8');
c = loadCSV('06_results/raw_controlled.csv');
[group,~,d,b] = findgroups(c.("题号"),c.D_depth,c.B_branch);
assert(numel(d)==75 && all(splitapply(@numel,c.rep,group)==3));
t = splitapply(@mean,c.completion_tokens,group);
assert(all(accumarray([b d],1,[3 5])==5,'all'));
v = accumarray([b d],t,[3 5],@mean);
f = figure('Color','w');
heatmap(1:5,1:3,v,'CellLabelFormat','%.1f','XLabel','设计深度','YLabel','设计广度','Title','每格五题的平均输出量（token）');
exportgraphics(f,fullfile(out,'controlled.png'),'Resolution',300);

r = loadCSV('06_results/raw_real60.csv');
h = loadCSV('07_rdag/D_B复核表_60题_已填.csv');
r = r(r.("题号")~="P052",:);
[g,id] = findgroups(r.("题号"));
assert(numel(id)==59 && all(splitapply(@numel,r.rep,g)==3));
[ok,j] = ismember(id,h.("题号")); assert(all(ok) && numel(unique(h.("题号")))==height(h));
y = splitapply(@mean,r.completion_tokens,g);
L = splitapply(@mean,r.prompt_tokens,g);
X = [ones(size(y)), log(h.("人工深度D")(j)), log(L)];
pred = zeros(size(y));
for i=1:numel(y)
    train = (1:numel(y))'~=i;
    beta = X(train,:)\log(y(train));
    smear = mean(exp(log(y(train))-X(train,:)*beta));
    pred(i) = smear*exp(X(i,:)*beta);
end
mae = mean(abs(pred-y));
assert(abs(mae-54.53)<0.02,'Check data version and labels.');
f = figure('Color','w'); scatter(y,pred,32,'filled'); hold on
lim = [0 ceil(max([y;pred])/100)*100]; plot(lim,lim,'k--');
axis equal; xlim(lim); ylim(lim); grid on
xlabel('实际题均输出（token）'); ylabel('留一预测输出（token）');
title(sprintf('M8：59 道题，平均绝对误差 %.2f token',mae));
exportgraphics(f,fullfile(out,'m8_loo.png'),'Resolution',300);
end
