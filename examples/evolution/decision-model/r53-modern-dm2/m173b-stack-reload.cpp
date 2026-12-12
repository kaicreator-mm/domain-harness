// M172 independent actual full-model reload verifier; no training or selection.
#include "llama.h"
#include "ggml-backend.h"

#include <iostream>
#include <fstream>
#include <iomanip>
#include <vector>
#include <array>
#include <string>
#include <stdexcept>
#include <cmath>
#include <algorithm>
#include <iterator>
constexpr int N=16;
using C=std::array<float,N>;
void req(bool b,const char*m){if(!b)throw std::runtime_error(m);}
std::string txt(const std::string&p){std::ifstream f(p,std::ios::binary);req(bool(f),"FILE");return {std::istreambuf_iterator<char>(f),{}};}
std::vector<llama_token> tok(const llama_vocab*v,const std::string&s){std::vector<llama_token>t(2048);int n=llama_tokenize(v,s.data(),s.size(),t.data(),t.size(),false,true);req(n>0&&n<=1024,"TOKEN");t.resize(n);return t;}
struct Row{std::string id;size_t prompt;std::vector<llama_token>t;};
std::vector<Row> load(const llama_vocab*v,const std::string&p,int count){std::ifstream f(p);std::vector<Row>r;std::string id,a,b;while(std::getline(f,id)){req(bool(std::getline(f,a))&&bool(std::getline(f,b)),"MANIFEST");auto t=tok(v,txt(a)),u=tok(v,txt(b));req(u.size()>t.size()&&std::equal(t.begin(),t.end(),u.begin())&&llama_vocab_is_eog(v,u.back()),"PREFIX");r.push_back({id,t.size(),u});}req(int(r.size())==count,"COUNT");return r;}
struct Capture{double ce{};size_t tokens{};std::vector<float> logits;};
int main(int argc,char**argv){try{
 req(argc==4+2*N,"ARGS model train cal basis1 basis2 basis3 basis4 16 fitted scales");
 C c{};bool nonzero=false;for(int i=0;i<N;i++){c[i]=std::stof(argv[4+N+i]);req(std::isfinite(c[i])&&std::abs(c[i])<=4,"SCALE");nonzero|=c[i]!=0;}req(nonzero,"ZERO_UPDATE");
 llama_backend_init();ggml_backend_load_all();auto dev=ggml_backend_dev_by_name("CUDA0");req(dev,"CUDA");ggml_backend_dev_t devices[]={dev,nullptr};llama_model_tensor_buft_override over[]={{"^token_embd\\.weight$",ggml_backend_dev_buffer_type(dev)},{nullptr,nullptr}};
 auto mp=llama_model_default_params();mp.devices=devices;mp.tensor_buft_overrides=over;mp.n_gpu_layers=-1;mp.split_mode=LLAMA_SPLIT_MODE_NONE;mp.main_gpu=0;mp.load_mode=LLAMA_LOAD_MODE_NONE;mp.lazy_mode=LLAMA_LAZY_MODE_OFF;mp.no_host=true;
 auto*m=llama_model_load_from_file(argv[1],mp);req(m,"MODEL");auto*v=llama_model_get_vocab(m);int nv=llama_vocab_n_tokens(v);req(nv==130560,"VOCAB");
 auto cp=llama_context_default_params();cp.n_ctx=1024;cp.n_batch=1024;cp.n_ubatch=1024;cp.n_seq_max=1;cp.n_threads=4;cp.n_threads_batch=4;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.type_k=GGML_TYPE_F16;cp.type_v=GGML_TYPE_F16;
 auto*ctx=llama_init_from_model(m,cp);req(ctx,"CTX");std::array<llama_adapter_lora*,N>ad;for(int i=0;i<N;i++){ad[i]=llama_adapter_lora_init(m,argv[4+i]);req(ad[i],"BASIS_ADAPTER");}
 std::vector<llama_adapter_lora*> second;std::vector<float> secondScales;for(int i=0;i<N;i++){if(c[i]==0)continue;auto* a=llama_adapter_lora_init(m,argv[4+i]);req(a,"SECOND_STACK");second.push_back(a);secondScales.push_back(c[i]);}
 auto train=load(v,argv[2],18),cal=load(v,argv[3],6);
 auto capture=[&](const std::vector<Row>&rows,int route){
  float one=1;C zero{};int rc=route==0?llama_set_adapters_lora(ctx,nullptr,0,nullptr):route==1?llama_set_adapters_lora(ctx,ad.data(),N,zero.data()):route==2?llama_set_adapters_lora(ctx,ad.data(),N,c.data()):llama_set_adapters_lora(ctx,second.data(),second.size(),secondScales.data());req(rc==0,"SET");
  Capture out;double sum=0;for(auto&row:rows){llama_memory_clear(llama_get_memory(ctx),true);auto batch=llama_batch_init(row.t.size()-1,0,1);batch.n_tokens=row.t.size()-1;for(size_t i=0;i+1<row.t.size();i++){batch.token[i]=row.t[i];batch.pos[i]=i;batch.n_seq_id[i]=1;batch.seq_id[i][0]=0;batch.logits[i]=i+1>=row.prompt;}req(llama_decode(ctx,batch)==0,"DECODE");llama_batch_free(batch);llama_synchronize(ctx);for(size_t j=row.prompt;j<row.t.size();j++){auto*z=llama_get_logits_ith(ctx,j-1);req(z,"LOGITS");req(out.tokens<512,"TOKEN_BUDGET");float max=*std::max_element(z,z+nv);double den=0;for(int k=0;k<nv;k++){req(std::isfinite(z[k]),"NONFINITE_LOGIT");den+=std::exp(double(z[k]-max));}sum+=std::log(den)+max-z[row.t[j]];out.logits.insert(out.logits.end(),z,z+nv);++out.tokens;}}
  req(out.tokens>0&&std::isfinite(sum),"LOSS");out.ce=sum/out.tokens;return out;};
 auto compare=[](const Capture&a,const Capture&b){req(a.tokens==b.tokens&&a.logits.size()==b.logits.size(),"TOKEN_COUNT");double err=0;for(size_t k=0;k<a.logits.size();k++)err=std::max(err,std::abs(double(a.logits[k])-b.logits[k]));return err;};
 bool pass=true;std::cout<<std::setprecision(12)<<"{\n\"splits\":[";
 for(int i=0;i<2;i++){const auto&rows=i?cal:train;auto base=capture(rows,0),zero=capture(rows,1),separate=capture(rows,2),mergedRun=capture(rows,3);double zerr=compare(base,zero),merr=compare(separate,mergedRun),delta=compare(base,mergedRun);
 bool ok=zerr<=.02&&std::abs(base.ce-zero.ce)<=.005&&merr<=.02&&std::abs(separate.ce-mergedRun.ce)<=.005&&delta>1e-4;pass&=ok;
 if(i)std::cout<<",";std::cout<<"{\"split\":\""<<(i?"cal":"train")<<"\",\"tokens\":"<<base.tokens<<",\"baseCE\":"<<base.ce<<",\"zeroCE\":"<<zero.ce<<",\"separateCE\":"<<separate.ce<<",\"reloadedStackCE\":"<<mergedRun.ce<<",\"zeroLogitError\":"<<zerr<<",\"stackReloadLogitError\":"<<merr<<",\"actualLogitDelta\":"<<delta<<",\"pass\":"<<(ok?"true":"false")<<"}";}
 std::cout<<"],\"panels\":8,\"status\":\""<<(pass?"RELOAD_PARITY_PASS":"RELOAD_PARITY_FAIL")<<"\"}\n";
 llama_set_adapters_lora(ctx,nullptr,0,nullptr);llama_free(ctx);llama_model_free(m);llama_backend_free();return pass?0:1;
 }catch(const std::exception&e){std::cerr<<"M173B_STACK_RELOAD_ERROR "<<e.what()<<std::endl;return 1;}}
