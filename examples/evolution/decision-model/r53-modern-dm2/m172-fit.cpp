// Actual Q4 full-model forward finite-difference optimization in a fixed rank-4 internal subspace.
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
using C=std::array<float,4>;
void req(bool b,const char*m){if(!b)throw std::runtime_error(m);}
std::string txt(const std::string&p){std::ifstream f(p,std::ios::binary);req(bool(f),"FILE");return {std::istreambuf_iterator<char>(f),{}};}
std::vector<llama_token> tok(const llama_vocab*v,const std::string&s){std::vector<llama_token>t(2048);int n=llama_tokenize(v,s.data(),s.size(),t.data(),t.size(),false,true);req(n>0&&n<=1024,"TOKEN");t.resize(n);return t;}
struct Row{std::string id;size_t prompt;std::vector<llama_token>t;};
std::vector<Row> load(const llama_vocab*v,const std::string&p,int count){std::ifstream f(p);std::vector<Row>r;std::string id,a,b;while(std::getline(f,id)){req(bool(std::getline(f,a))&&bool(std::getline(f,b)),"MANIFEST");auto t=tok(v,txt(a)),u=tok(v,txt(b));req(u.size()>t.size()&&std::equal(t.begin(),t.end(),u.begin())&&llama_vocab_is_eog(v,u.back()),"PREFIX");r.push_back({id,t.size(),u});}req(int(r.size())==count,"COUNT");return r;}
int main(int argc,char**argv){try{
 req(argc==9,"ARGS model train cal output basis1 basis2 basis3 basis4");
 llama_backend_init();ggml_backend_load_all();auto dev=ggml_backend_dev_by_name("CUDA0");req(dev,"CUDA");ggml_backend_dev_t devices[]={dev,nullptr};llama_model_tensor_buft_override over[]={{"^token_embd\\.weight$",ggml_backend_dev_buffer_type(dev)},{nullptr,nullptr}};
 auto mp=llama_model_default_params();mp.devices=devices;mp.tensor_buft_overrides=over;mp.n_gpu_layers=-1;mp.split_mode=LLAMA_SPLIT_MODE_NONE;mp.main_gpu=0;mp.load_mode=LLAMA_LOAD_MODE_NONE;mp.lazy_mode=LLAMA_LAZY_MODE_OFF;mp.no_host=true;
 auto*m=llama_model_load_from_file(argv[1],mp);req(m,"MODEL");auto*v=llama_model_get_vocab(m);int nv=llama_vocab_n_tokens(v);req(nv==130560,"VOCAB");
 auto cp=llama_context_default_params();cp.n_ctx=1024;cp.n_batch=1024;cp.n_ubatch=1024;cp.n_seq_max=1;cp.n_threads=4;cp.n_threads_batch=4;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.type_k=GGML_TYPE_F16;cp.type_v=GGML_TYPE_F16;
 auto*ctx=llama_init_from_model(m,cp);req(ctx,"CTX");std::array<llama_adapter_lora*,4>ad;for(int i=0;i<4;i++){ad[i]=llama_adapter_lora_init(m,argv[5+i]);req(ad[i],"INTERNAL_ADAPTER");}
 auto train=load(v,argv[2],6),cal=load(v,argv[3],3);int panels=0;
 auto loss=[&](const std::vector<Row>&rows,C c){req(llama_set_adapters_lora(ctx,ad.data(),4,c.data())==0,"SET");double sum=0;int tokens=0;for(auto&row:rows){llama_memory_clear(llama_get_memory(ctx),true);auto batch=llama_batch_init(row.t.size()-1,0,1);batch.n_tokens=row.t.size()-1;for(size_t i=0;i+1<row.t.size();i++){batch.token[i]=row.t[i];batch.pos[i]=i;batch.n_seq_id[i]=1;batch.seq_id[i][0]=0;batch.logits[i]=i+1>=row.prompt;}req(llama_decode(ctx,batch)==0,"DECODE");llama_batch_free(batch);llama_synchronize(ctx);for(size_t j=row.prompt;j<row.t.size();j++){auto*z=llama_get_logits_ith(ctx,j-1);req(z,"LOGITS");float max=*std::max_element(z,z+nv);double den=0;for(int k=0;k<nv;k++)den+=std::exp(double(z[k]-max));sum+=std::log(den)+max-z[row.t[j]];++tokens;}}++panels;req(panels<=21,"PANEL_BUDGET");req(tokens>0&&std::isfinite(sum),"LOSS");return sum/tokens;};
 // Zero-scale adapter equivalence against unadapted path (same graph runtime).
 C c{};double base=loss(train,c),cal0=loss(cal,c),best=base;std::cout<<std::setprecision(12)<<"BASE "<<base<<" CAL "<<cal0<<std::endl;
 std::ofstream out(argv[4]);req(bool(out),"OUTPUT");out<<std::setprecision(12);out<<"{\n\"baseTrainCE\":"<<base<<",\"baseCalCE\":"<<cal0<<",\"rounds\":[";
 for(int s=0;s<2;s++){C g{},next=c;double plus[4],minus[4];for(int i=0;i<4;i++){C a=c,b=c;a[i]+=1;b[i]-=1;plus[i]=loss(train,a);minus[i]=loss(train,b);g[i]=(plus[i]-minus[i])/2;next[i]=std::clamp(c[i]-(g[i]>0?.5f:g[i]<0?-.5f:0.f),-4.f,4.f);}
 double z=loss(train,next);bool accept=z<best;if(accept){best=z;c=next;}if(s)out<<",";out<<"{\"step\":"<<s+1<<",\"plus\":[";for(int i=0;i<4;i++)out<<(i?",":"")<<plus[i];out<<"],\"minus\":[";for(int i=0;i<4;i++)out<<(i?",":"")<<minus[i];out<<"],\"gradient\":[";for(int i=0;i<4;i++)out<<(i?",":"")<<g[i];out<<"],\"candidateCE\":"<<z<<",\"accepted\":"<<(accept?"true":"false")<<"}";out.flush();std::cout<<"ROUND "<<s+1<<" CANDIDATE "<<z<<" ACCEPT "<<accept<<std::endl;}
 double cal1=loss(cal,c);out<<"],\"scales\":[";for(int i=0;i<4;i++)out<<(i?",":"")<<c[i];out<<"],\"trainCE\":"<<best<<",\"calCE\":"<<cal1<<",\"panels\":"<<panels<<"}\n";out.close();
 llama_set_adapters_lora(ctx,nullptr,0,nullptr);llama_free(ctx);llama_model_free(m);llama_backend_free();return 0;
 }catch(const std::exception&e){std::cerr<<"M172_ERROR "<<e.what()<<std::endl;return 1;}}
