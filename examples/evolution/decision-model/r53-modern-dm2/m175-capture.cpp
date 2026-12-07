#include "llama.h"
#include "ggml-backend.h"
#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <map>
#include <cstring>
#include <stdexcept>
#include <filesystem>
#include <algorithm>
void req(bool b,const char*m){if(!b)throw std::runtime_error(m);}
struct Capture{std::map<std::string,std::vector<float>> data;std::map<std::string,std::vector<int32_t>> ints;std::map<std::string,std::vector<int64_t>> shapes;};
bool callback(ggml_tensor*t,bool ask,void*opaque){
 auto& c=*static_cast<Capture*>(opaque);std::string n=t->name;
 bool want=n=="attn_gated-27"||n=="ffn_inp-27"||n=="ffn_norm-27"||n=="ffn_moe_topk-27"||n=="ffn_out-27"||n=="result_norm";
 if(ask)return want;
 if(!want)return true;
 req(t->type==GGML_TYPE_F32||t->type==GGML_TYPE_I32,"TYPE");
 std::vector<unsigned char>raw(ggml_nbytes(t));ggml_backend_tensor_get(t,raw.data(),0,raw.size());
 c.shapes[n]={t->ne[0],t->ne[1],t->ne[2],t->ne[3]};auto&f=c.data[n];auto&ii=c.ints[n];f.clear();ii.clear();
 for(int64_t l=0;l<t->ne[3];l++)for(int64_t k=0;k<t->ne[2];k++)for(int64_t j=0;j<t->ne[1];j++)for(int64_t i=0;i<t->ne[0];i++){
 size_t off=l*t->nb[3]+k*t->nb[2]+j*t->nb[1]+i*t->nb[0];req(off+4<=raw.size(),"STRIDE");if(t->type==GGML_TYPE_F32){float v;std::memcpy(&v,raw.data()+off,4);f.push_back(v);}else{int32_t v;std::memcpy(&v,raw.data()+off,4);ii.push_back(v);}
 }return true;
}
template<class T>void save(const std::string&p,const std::vector<T>&v){std::ofstream f(p,std::ios::binary);f.write(reinterpret_cast<const char*>(v.data()),v.size()*sizeof(T));req(bool(f),"WRITE");}
int main(int argc,char**argv){try{req(argc==4,"ARGS model output adapter-or-dash");std::filesystem::create_directories(argv[2]);
 llama_backend_init();ggml_backend_load_all();auto dev=ggml_backend_dev_by_name("CUDA0");req(dev,"CUDA");ggml_backend_dev_t devices[]={dev,nullptr};llama_model_tensor_buft_override over[]={{"^token_embd\\.weight$",ggml_backend_dev_buffer_type(dev)},{nullptr,nullptr}};
 auto mp=llama_model_default_params();mp.devices=devices;mp.tensor_buft_overrides=over;mp.n_gpu_layers=-1;mp.split_mode=LLAMA_SPLIT_MODE_NONE;mp.main_gpu=0;mp.load_mode=LLAMA_LOAD_MODE_NONE;mp.lazy_mode=LLAMA_LAZY_MODE_OFF;mp.no_host=true;
 auto*m=llama_model_load_from_file(argv[1],mp);req(m,"MODEL");auto*v=llama_model_get_vocab(m);int nv=llama_vocab_n_tokens(v);req(nv==130560,"VOCAB");
 auto cp=llama_context_default_params();cp.n_ctx=1024;cp.n_batch=1024;cp.n_ubatch=1024;cp.n_seq_max=1;cp.n_threads=4;cp.n_threads_batch=4;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.type_k=GGML_TYPE_F16;cp.type_v=GGML_TYPE_F16;

 Capture cap;cp.cb_eval=callback;cp.cb_eval_user_data=&cap;
 auto*ctx=llama_init_from_model(m,cp);req(ctx,"CTX");llama_adapter_lora*ad=nullptr;if(std::string(argv[3])!="-"){ad=llama_adapter_lora_init(m,argv[3]);req(ad,"ADAPTER");float scale=1;req(llama_set_adapters_lora(ctx,&ad,1,&scale)==0,"SET");}
 const std::vector<std::string> seqs={"The maintenance team recorded the pressure reading before lunch.","The archive contains a blue folder and a signed inventory."};
 for(size_t s=0;s<seqs.size();s++){cap=Capture{};auto&text=seqs[s];std::vector<llama_token> t(256);int n=llama_tokenize(v,text.data(),text.size(),t.data(),t.size(),true,true);req(n>4&&n<256,"TOKENS");t.resize(n);
 llama_memory_clear(llama_get_memory(ctx),true);auto batch=llama_batch_init(n-1,0,1);batch.n_tokens=n-1;for(int j=0;j<n-1;j++){batch.token[j]=t[j];batch.pos[j]=j;batch.n_seq_id[j]=1;batch.seq_id[j][0]=0;batch.logits[j]=j>=n-3;}req(llama_decode(ctx,batch)==0,"DECODE");llama_batch_free(batch);llama_synchronize(ctx);
 std::string d=std::string(argv[2])+"/"+std::to_string(s);std::filesystem::create_directory(d);std::ofstream meta(d+"/shape.tsv");for(auto&[name,shape]:cap.shapes){meta<<name;for(auto x:shape)meta<<"\t"<<x;meta<<"\n";if(!cap.data[name].empty())save(d+"/"+name+".f32",cap.data[name]);else save(d+"/"+name+".i32",cap.ints[name]);}
 std::vector<float> logits;std::vector<int32_t> targets,positions;for(int j=n-3;j<n-1;j++){auto*z=llama_get_logits_ith(ctx,j);req(z,"LOGITS");logits.insert(logits.end(),z,z+nv);targets.push_back(t[j+1]);positions.push_back(j);}save(d+"/logits.f32",logits);save(d+"/target.i32",targets);save(d+"/positions.i32",positions);
 for(auto name:{"attn_gated-27","ffn_inp-27","ffn_norm-27","ffn_moe_topk-27","ffn_out-27","result_norm"})req(cap.shapes.count(name),"MISSING_CAPTURE");std::cout<<"CAPTURE "<<s<<" tokens "<<n<<" tensors "<<cap.shapes.size()<<std::endl;
 }llama_free(ctx);llama_model_free(m);llama_backend_free();return 0;}catch(const std::exception&e){std::cerr<<"M175_CAPTURE "<<e.what()<<std::endl;return 1;}}
